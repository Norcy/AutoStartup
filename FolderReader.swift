import AppKit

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
    let bookmark = storage.appendingPathComponent("tasks.bookmark")
    guard arguments.count == 2, authorizing || arguments.first == "--read" else {
        throw CocoaError(.fileReadInvalidFileName)
    }
    if authorizing {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.activate(ignoringOtherApps: true)
        let panel = NSOpenPanel()
        panel.title = "Authorize AutoStartup"
        panel.message = "Select the task folder containing \(arguments[1])."
        panel.prompt = "Allow Read Access"
        panel.directoryURL = URL(fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true)
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let folder = panel.url else {
            exit(1)
        }

        _ = try Data(contentsOf: fileURL(in: folder, relativePath: arguments[1]))
        let data = try folder.bookmarkData(options: [.withSecurityScope, .securityScopeAllowOnlyReadAccess])
        try FileManager.default.createDirectory(at: storage, withIntermediateDirectories: true)
        try data.write(to: bookmark, options: .atomic)
        print(folder.path)
    } else {
        var stale = false
        let folder = try URL(
            resolvingBookmarkData: Data(contentsOf: bookmark), options: [.withSecurityScope, .withoutUI],
            relativeTo: nil, bookmarkDataIsStale: &stale
        )
        guard folder.startAccessingSecurityScopedResource() else {
            throw CocoaError(.fileReadNoPermission)
        }
        defer { folder.stopAccessingSecurityScopedResource() }
        FileHandle.standardOutput.write(try Data(contentsOf: fileURL(in: folder, relativePath: arguments[1])))
    }
} catch {
    FileHandle.standardError.write(Data("AutoStartup: \(error.localizedDescription)\n".utf8))
    if authorizing {
        let alert = NSAlert(error: error)
        alert.runModal()
    }
    exit(1)
}
