import AppKit
import CryptoKit

func fileURL(in directory: URL, relativePath: String) throws -> URL {
    let root = directory.resolvingSymlinksInPath().standardizedFileURL
    let file = root.appendingPathComponent(relativePath).resolvingSymlinksInPath().standardizedFileURL
    let parts = relativePath.split(separator: "/")
    guard !relativePath.hasPrefix("/"), !parts.contains(".."), file.pathComponents.starts(with: root.pathComponents) else {
        throw CocoaError(.fileReadNoPermission)
    }
    return file
}

func bookmarkURL(in storage: URL, for folder: URL) -> URL {
    let hash = SHA256.hash(data: Data(folder.path.utf8)).map { String(format: "%02x", $0) }.joined()
    return storage.appendingPathComponent("\(hash).bookmark")
}

let arguments = Array(CommandLine.arguments.dropFirst())
let authorizing = arguments.first == "--authorize"

do {
    let storage = try FileManager.default.url(
        for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: false
    ).appendingPathComponent("AutoStartup", isDirectory: true)
    guard arguments.count == 2, authorizing || arguments.first == "--read" else {
        throw CocoaError(.fileReadInvalidFileName)
    }
    let scriptReader = Bundle.main.bundleIdentifier == "com.norcy.AutoStartup.script-reader"
    let path = arguments[1]
    if scriptReader && !path.hasPrefix("/") {
        throw CocoaError(.fileReadInvalidFileName)
    }
    let script = scriptReader ? URL(fileURLWithPath: path).standardizedFileURL : nil
    var relativePath = path
    var bookmark = storage.appendingPathComponent("tasks.bookmark")

    if authorizing {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.activate(ignoringOtherApps: true)
        let panel = NSOpenPanel()
        panel.title = "Authorize AutoStartup"
        panel.message = "Select the folder containing \(script?.lastPathComponent ?? path). You can select a parent folder to include its subfolders."
        panel.prompt = "Allow Read Access"
        panel.directoryURL = script?.deletingLastPathComponent() ?? URL(
            fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true
        )
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let selected = panel.url else {
            exit(1)
        }

        let folder = selected.standardizedFileURL
        if let script {
            guard script.pathComponents.starts(with: folder.pathComponents) else {
                throw CocoaError(.fileReadNoPermission)
            }
            relativePath = script.pathComponents.dropFirst(folder.pathComponents.count).joined(separator: "/")
            bookmark = bookmarkURL(in: storage, for: folder)
        }
        _ = try Data(contentsOf: fileURL(in: folder, relativePath: relativePath))
        let data = try folder.bookmarkData(options: [.withSecurityScope, .securityScopeAllowOnlyReadAccess])
        try FileManager.default.createDirectory(at: storage, withIntermediateDirectories: true)
        try data.write(to: bookmark, options: .atomic)
        print(folder.path)
    } else {
        if let script {
            // 从脚本所在目录逐级向上找授权，同一目录下的任务可以复用权限。
            var folder = script.deletingLastPathComponent()
            bookmark = bookmarkURL(in: storage, for: folder)
            while !FileManager.default.fileExists(atPath: bookmark.path) {
                if folder.path == "/" {
                    throw CocoaError(.fileReadNoPermission)
                }
                folder.deleteLastPathComponent()
                bookmark = bookmarkURL(in: storage, for: folder)
            }
            relativePath = script.pathComponents.dropFirst(folder.pathComponents.count).joined(separator: "/")
        }
        var stale = false
        let folder = try URL(
            resolvingBookmarkData: Data(contentsOf: bookmark), options: [.withSecurityScope, .withoutUI],
            relativeTo: nil, bookmarkDataIsStale: &stale
        )
        guard folder.startAccessingSecurityScopedResource() else {
            throw CocoaError(.fileReadNoPermission)
        }
        defer { folder.stopAccessingSecurityScopedResource() }
        FileHandle.standardOutput.write(try Data(contentsOf: fileURL(in: folder, relativePath: relativePath)))
    }
} catch {
    FileHandle.standardError.write(Data("AutoStartup: \(error.localizedDescription)\n".utf8))
    if authorizing {
        let alert = NSAlert(error: error)
        alert.runModal()
    }
    if (error as NSError).domain == NSCocoaErrorDomain && (error as NSError).code == CocoaError.fileReadNoPermission.rawValue {
        exit(77)
    }
    exit(1)
}
