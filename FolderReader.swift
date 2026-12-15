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
let scriptReader = Bundle.main.bundleIdentifier == "com.norcy.AutoStartup.script-reader"
let grantWrite = scriptReader && arguments.first == "--authorize-write"
let writing = scriptReader && arguments.first == "--write"
let authorizing = grantWrite || arguments.first == "--authorize"

do {
    let storage = try FileManager.default.url(
        for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: false
    ).appendingPathComponent("AutoStartup", isDirectory: true)
    guard arguments.count == 2, authorizing || writing || arguments.first == "--read" else {
        throw CocoaError(.fileReadInvalidFileName)
    }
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
        panel.message = scriptReader
            ? "Select a folder to grant AutoStartup read access."
            : "Select the task folder containing \(path)."
        panel.prompt = "Allow Read Access"
        panel.directoryURL = script?.deletingLastPathComponent() ?? URL(
            fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true
        )
        if grantWrite {
            panel.message = "允许 AutoStartup 读取和写入所选目录及其子目录。"
            panel.prompt = "授权读写"
            panel.directoryURL = script
        }
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let selected = panel.url else {
            exit(1)
        }

        let folder = selected.standardizedFileURL
        if grantWrite && folder.path != script?.path {
            throw CocoaError(.fileWriteNoPermission)
        }
        if scriptReader {
            // 记住用户实际选择的目录。脚本是否可读由后台运行前检查。
            bookmark = bookmarkURL(in: storage, for: folder)
        } else {
            _ = try Data(contentsOf: fileURL(in: folder, relativePath: relativePath))
        }
        // 常规脚本授权仍保存只读书签，只有显式确认读写时才替换同一目录的权限。
        var options: URL.BookmarkCreationOptions = [.withSecurityScope]
        if !grantWrite {
            options.insert(.securityScopeAllowOnlyReadAccess)
        }
        let data = try folder.bookmarkData(options: options)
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
        let file = try fileURL(in: folder, relativePath: relativePath)
        if writing {
            try FileHandle.standardInput.readDataToEndOfFile().write(to: file, options: .atomic)
        } else {
            FileHandle.standardOutput.write(try Data(contentsOf: file))
        }
    }
} catch {
    FileHandle.standardError.write(Data("AutoStartup: \(error.localizedDescription)\n".utf8))
    if authorizing {
        let alert = NSAlert(error: error)
        alert.runModal()
    }
    // 调用方可以重建不存在的文件，但不能把没有授权当成文件缺失。
    if scriptReader && arguments.first == "--read", case CocoaError.fileReadNoSuchFile = error {
        exit(EX_NOINPUT)
    }
    if (error as NSError).domain == NSCocoaErrorDomain && (error as NSError).code == CocoaError.fileReadNoPermission.rawValue {
        exit(77)
    }
    exit(1)
}
