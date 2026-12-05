import AppKit
import CryptoKit

func fileURL(in directory: URL, relativePath: String) throws -> URL {
    let root = directory.resolvingSymlinksInPath().standardizedFileURL
    let file = root.appendingPathComponent(relativePath).resolvingSymlinksInPath().standardizedFileURL
    let parts = relativePath.split(separator: "/")
    guard !relativePath.hasPrefix("/"), !parts.contains(".."), file.path.hasPrefix(root.path + "/") else {
        throw CocoaError(.fileReadNoPermission)
    }
    return file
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
    let relativePath: String
    let expectedFolder: URL?
    let bookmark: URL
    if scriptReader {
        guard path.hasPrefix("/") else {
            throw CocoaError(.fileReadInvalidFileName)
        }
        let script = URL(fileURLWithPath: path).standardizedFileURL
        let parent = script.deletingLastPathComponent()
        let hash = SHA256.hash(data: Data(parent.path.utf8)).map { String(format: "%02x", $0) }.joined()
        relativePath = script.lastPathComponent
        expectedFolder = parent
        // 授权脚本所在目录，代码文件被编辑器替换后仍能读取最新版本。
        bookmark = storage.appendingPathComponent("\(hash).bookmark")
    } else {
        relativePath = path
        expectedFolder = nil
        bookmark = storage.appendingPathComponent("tasks.bookmark")
    }

    if authorizing {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.activate(ignoringOtherApps: true)
        let panel = NSOpenPanel()
        panel.title = "Authorize AutoStartup"
        panel.message = "Select the folder containing \(relativePath)."
        panel.prompt = "Allow Read Access"
        panel.directoryURL = expectedFolder ?? URL(
            fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true
        )
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let folder = panel.url else {
            exit(1)
        }

        if let expectedFolder,
           expectedFolder.resolvingSymlinksInPath().path != folder.resolvingSymlinksInPath().path {
            throw CocoaError(.fileReadNoPermission)
        }
        _ = try Data(contentsOf: fileURL(in: folder, relativePath: relativePath))
        let data = try folder.bookmarkData(options: [.withSecurityScope, .securityScopeAllowOnlyReadAccess])
        try FileManager.default.createDirectory(at: storage, withIntermediateDirectories: true)
        try data.write(to: bookmark, options: .atomic)
        print(folder.path)
    } else {
        if scriptReader && !FileManager.default.fileExists(atPath: bookmark.path) {
            throw CocoaError(.fileReadNoPermission)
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
