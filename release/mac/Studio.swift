// Kunai macOS 客户端：连接 Kunai 服务，管理工作目录与下载。功能与 release/win/Studio.cs 对齐。
// 客户端不含任何模型 Key；账号、会员和平台模型都由所连接的服务端判断。
import AppKit
import Network
import WebKit

@main
enum KunaiMain {
    static func main() {
        let app = NSApplication.shared
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let studio = Studio(storage: support.appendingPathComponent("Kunai/Studio", isDirectory: true))
        app.delegate = studio
        app.setActivationPolicy(.regular)
        withExtendedLifetime(studio) { app.run() }
    }
}

final class Studio: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate,
                    WKDownloadDelegate {
    private let title = "Kunai 科研工作台"
    private let stateDir: URL
    private var settingsFile: URL { stateDir.appendingPathComponent("workspace.txt") }
    private var window: NSWindow!
    private var web: WKWebView!
    private var popups: [NSWindow] = []
    private let address = NSTextField(string: "")
    private let folder = NSTextField(labelWithString: "")
    private let status = NSTextField(labelWithString: "")
    private lazy var connectButton = makeButton("连接", #selector(connectClicked(_:)))
    private lazy var chooseButton = makeButton("选择工作目录", #selector(chooseClicked(_:)))
    private lazy var openButton = makeButton("打开目录", #selector(openClicked(_:)))
    private var serverOrigin: String?   // 同源比较用，端口补全
    private var serverAddress: String?  // 显示和保存用
    private var workspace: URL?

    init(storage: URL) {
        stateDir = storage
        super.init()
    }

    private func makeButton(_ label: String, _ action: Selector) -> NSButton {
        let button = NSButton(title: label, target: self, action: action)
        button.bezelStyle = .rounded
        return button
    }

    // MARK: 启动与界面

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = makeMenu()
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self

        address.placeholderString = "https://你的域名"
        address.setAccessibilityLabel("Kunai 服务地址")
        address.cell?.sendsActionOnEndEditing = false
        address.target = self
        address.action = #selector(connectClicked(_:))
        folder.lineBreakMode = .byTruncatingMiddle
        folder.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        folder.setContentCompressionResistancePriority(NSLayoutConstraint.Priority(1), for: .horizontal)

        let bar = NSStackView(views: [NSTextField(labelWithString: "服务地址"), address, connectButton,
                                      chooseButton, folder, openButton, status])
        bar.orientation = .horizontal
        bar.alignment = .centerY
        bar.distribution = .fill
        bar.spacing = 8
        bar.edgeInsets = NSEdgeInsets(top: 6, left: 10, bottom: 6, right: 10)
        let root = NSView()
        for view in [bar, web!] as [NSView] {
            view.translatesAutoresizingMaskIntoConstraints = false
            root.addSubview(view)
        }
        NSLayoutConstraint.activate([
            address.widthAnchor.constraint(equalToConstant: 252),
            bar.topAnchor.constraint(equalTo: root.topAnchor),
            bar.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            bar.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            web.topAnchor.constraint(equalTo: bar.bottomAnchor),
            web.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            web.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            web.bottomAnchor.constraint(equalTo: root.bottomAnchor),
        ])

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1350, height: 880),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = title
        window.minSize = NSSize(width: 850, height: 540)
        window.contentView = root
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        connectButton.isEnabled = false
        openButton.isEnabled = false
        DispatchQueue.main.async { self.start() }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func windowWillClose(_ notification: Notification) {
        guard let closing = notification.object as? NSWindow else { return }
        if closing === window {
            NSApp.terminate(nil)
        } else {
            popups.removeAll { $0 === closing }
        }
    }

    private func start() {
        let fm = FileManager.default
        do {
            try fm.createDirectory(at: stateDir, withIntermediateDirectories: true)
        } catch {
            notify("无法创建配置目录，本次设置将在退出后失效。\n" + error.localizedDescription)
        }
        let saved = (try? String(contentsOf: settingsFile, encoding: .utf8))?
            .split(whereSeparator: \.isNewline).map(String.init) ?? []
        address.stringValue = saved.first ??
            ProcessInfo.processInfo.environment["KUNAI_SERVER_URL"] ?? "http://127.0.0.1:8000"
        var isDir: ObjCBool = false
        let last = saved.count > 1 ? saved[1] : ""
        let work: URL
        if !last.isEmpty && fm.fileExists(atPath: last, isDirectory: &isDir) && isDir.boolValue {
            work = URL(fileURLWithPath: last, isDirectory: true)
        } else {
            work = fm.urls(for: .documentDirectory, in: .userDomainMask)[0]
                .appendingPathComponent("Kunai", isDirectory: true)
        }
        status.stringValue = "正在启动"
        if !setWorkspace(work) { pickFolder() }
        if connectButton.isEnabled { connectServer() }
    }
    private func makeMenu() -> NSMenu {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "隐藏 Kunai", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "退出 Kunai", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        main.addItem(appItem)
        // 没有编辑菜单时，文本框和网页里的 ⌘C / ⌘V 不生效。
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "编辑")
        edit.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        main.addItem(editItem)
        let viewItem = NSMenuItem()
        let view = NSMenu(title: "显示")
        view.addItem(withTitle: "重新载入", action: #selector(reloadClicked(_:)), keyEquivalent: "r").target = self
        viewItem.submenu = view
        main.addItem(viewItem)
        return main
    }

    private func notify(_ message: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = message
        alert.runModal()
    }

    // MARK: 设置与工作目录

    private func saveSettings() {
        guard let server = serverAddress, let dir = workspace else { return }
        do {
            try (server + "\n" + dir.path + "\n").write(to: settingsFile, atomically: true, encoding: .utf8)
        } catch {
            notify("本次设置将在退出后失效。\n" + error.localizedDescription)
        }
    }

    @discardableResult
    private func setWorkspace(_ url: URL) -> Bool {
        let fm = FileManager.default
        do {
            try fm.createDirectory(at: url, withIntermediateDirectories: true)
            let probe = url.appendingPathComponent(".kunai-" + UUID().uuidString)
            try Data().write(to: probe)
            try fm.removeItem(at: probe)
            workspace = url.standardizedFileURL
            folder.stringValue = workspace!.path
            folder.toolTip = workspace!.path
            openButton.isEnabled = true
            connectButton.isEnabled = true
            saveSettings()
            return true
        } catch {
            notify("请选择可写入的工作目录。\n" + error.localizedDescription)
            return false
        }
    }

    private func pickFolder() {
        let panel = NSOpenPanel()
        panel.message = "选择 Kunai 工作目录，下载的数据、图表和任务包将保存在这里。"
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        if let dir = workspace { panel.directoryURL = dir }
        if panel.runModal() == .OK, let url = panel.url { setWorkspace(url) }
    }

    @objc private func chooseClicked(_ sender: Any?) { pickFolder() }

    @objc private func openClicked(_ sender: Any?) {
        if let dir = workspace, !NSWorkspace.shared.open(dir) { notify("无法打开目录：" + dir.path) }
    }

    @objc private func connectClicked(_ sender: Any?) {
        if connectButton.isEnabled { connectServer() }
    }

    @objc private func reloadClicked(_ sender: Any?) {
        if serverOrigin != nil { web.reload() }
    }

    // MARK: 连接与导航

    /// scheme://host:port，端口缺省时补默认端口，用于同源比较。
    private static func origin(of url: URL) -> String? {
        guard let scheme = url.scheme?.lowercased(), scheme == "https" || scheme == "http",
              let raw = url.host?.lowercased(), !raw.isEmpty else { return nil }
        let host = raw.trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        let port = url.port ?? (scheme == "https" ? 443 : 80)
        let shown = host.contains(":") ? "[" + host + "]" : host
        return scheme + "://" + shown + ":" + String(port)
    }

    private static func isLoopback(_ host: String) -> Bool {
        let h = host.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        if h == "localhost" { return true }
        if let v4 = IPv4Address(h) { return v4.isLoopback }
        if let v6 = IPv6Address(h) { return v6.isLoopback }
        return false
    }

    private func connectServer() {
        let text = address.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let parts = URLComponents(string: text), let url = parts.url, let host = parts.host, !host.isEmpty,
              let scheme = parts.scheme?.lowercased(),
              scheme == "https" || (scheme == "http" && Studio.isLoopback(host)),
              parts.user == nil, parts.password == nil, parts.query == nil, parts.fragment == nil,
              Studio.origin(of: url) != nil else {
            notify("请输入 Kunai 的 HTTPS 服务地址，或本机地址，例如 http://127.0.0.1:8000")
            window.makeFirstResponder(address)
            return
        }
        // 只保留 scheme://host:port，去掉用户输入的路径。
        guard let root = URL(string: "/", relativeTo: url)?.absoluteURL,
              let page = URL(string: "/#/studio", relativeTo: root)?.absoluteURL else { return }
        serverOrigin = Studio.origin(of: root)
        var shown = root.absoluteString
        if shown.hasSuffix("/") { shown.removeLast() }
        serverAddress = shown
        address.stringValue = shown
        status.stringValue = "连接中"
        saveSettings()
        web.load(URLRequest(url: page))
    }

    private func sameServer(_ url: URL?) -> Bool {
        guard let url = url, let server = serverOrigin else { return false }
        return Studio.origin(of: url) == server
    }

    private func openExternally(_ url: URL?) {
        guard let url = url, let scheme = url.scheme?.lowercased(), scheme == "https" || scheme == "http" else { return }
        NSWorkspace.shared.open(url)
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 preferences: WKWebpagePreferences,
                 decisionHandler: @escaping (WKNavigationActionPolicy, WKWebpagePreferences) -> Void) {
        let url = action.request.url
        let scheme = url?.scheme?.lowercased() ?? ""
        if action.shouldPerformDownload && (sameServer(url) || scheme == "blob" || scheme == "data") {
            decisionHandler(.download, preferences)
            return
        }
        if sameServer(url) {
            decisionHandler(.allow, preferences)
            return
        }
        // 页面内的子框架允许本页生成的空白页和 blob 预览，主框架只允许连接的服务。
        let mainFrame = action.targetFrame?.isMainFrame ?? true
        if !mainFrame && (scheme == "about" || scheme == "blob" || scheme == "data") {
            decisionHandler(.allow, preferences)
            return
        }
        decisionHandler(.cancel, preferences)
        if action.navigationType == .linkActivated { openExternally(url) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let attachment = (response.response as? HTTPURLResponse)?
            .value(forHTTPHeaderField: "Content-Disposition")?.lowercased().hasPrefix("attachment") ?? false
        decisionHandler(attachment || !response.canShowMIMEType ? .download : .allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if webView === web { status.stringValue = "已连接" }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        loadFailed(webView, error)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        loadFailed(webView, error)
    }

    private func loadFailed(_ webView: WKWebView, _ error: Error) {
        let e = error as NSError
        // 被策略拦截或转成下载的导航也会报失败，不算连接问题。
        if (e.domain == NSURLErrorDomain && e.code == NSURLErrorCancelled) ||
            (e.domain == "WebKitErrorDomain" && e.code == 102) { return }
        if webView === web { status.stringValue = "请检查服务地址" }
    }

    // MARK: 弹窗、文件选择和网页对话框

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        guard sameServer(action.request.url) || action.request.url == nil ||
              action.request.url?.absoluteString == "about:blank" else {
            openExternally(action.request.url)
            return nil
        }
        let child = WKWebView(frame: .zero, configuration: configuration)
        child.navigationDelegate = self
        child.uiDelegate = self
        let popup = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1000, height: 720),
                             styleMask: [.titled, .closable, .miniaturizable, .resizable],
                             backing: .buffered, defer: false)
        popup.title = title
        popup.contentView = child
        popup.isReleasedWhenClosed = false
        popup.delegate = self
        popup.center()
        popup.makeKeyAndOrderFront(nil)
        popups.append(popup)
        return child
    }

    func webViewDidClose(_ webView: WKWebView) {
        webView.window?.close()
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        if let dir = workspace { panel.directoryURL = dir }
        completionHandler(panel.runModal() == .OK ? panel.urls : nil)
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        notify(message)
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        completionHandler(alert.runModal() == .alertFirstButtonReturn)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (String?) -> Void) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = prompt
        let input = NSTextField(string: defaultText ?? "")
        input.frame = NSRect(x: 0, y: 0, width: 320, height: 24)
        alert.accessoryView = input
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        alert.window.initialFirstResponder = input
        completionHandler(alert.runModal() == .alertFirstButtonReturn ? input.stringValue : nil)
    }

    // MARK: 下载到工作目录

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        guard let dir = workspace else {
            completionHandler(nil)
            return
        }
        var name = (suggestedFilename as NSString).lastPathComponent
            .replacingOccurrences(of: ":", with: "_").trimmingCharacters(in: .whitespaces)
        if name.isEmpty || name.hasPrefix(".") { name = "download" + name }
        let stem = (name as NSString).deletingPathExtension
        let ext = (name as NSString).pathExtension
        var target = dir.appendingPathComponent(name)
        var n = 1
        while FileManager.default.fileExists(atPath: target.path) {
            target = dir.appendingPathComponent(stem + " (" + String(n) + ")" + (ext.isEmpty ? "" : "." + ext))
            n += 1
        }
        status.stringValue = "下载中"
        completionHandler(target)
    }

    func downloadDidFinish(_ download: WKDownload) {
        status.stringValue = "下载完成"
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        status.stringValue = "下载中断"
    }
}
