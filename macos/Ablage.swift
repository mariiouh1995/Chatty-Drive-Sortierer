import AppKit
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, NSWindowDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var backend: Process?
    var serviceURL: URL?
    var startupTimer: Timer?
    var started = false
    var stopping = false
    var output = Data()

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Über Ablage", action: #selector(about), keyEquivalent: "")
        appMenu.addItem(withTitle: "Im Browser öffnen", action: #selector(openBrowser), keyEquivalent: "b")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Ablage beenden", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let appItem = NSMenuItem(); appItem.submenu = appMenu; menu.addItem(appItem)
        let editMenu = NSMenu(title: "Bearbeiten")
        for (title,action,key) in [("Widerrufen","undo:","z"),("Ausschneiden","cut:","x"),("Kopieren","copy:","c"),("Einfügen","paste:","v"),("Alles auswählen","selectAll:","a")] {
            editMenu.addItem(withTitle:title,action:Selector(action),keyEquivalent:key)
        }
        let editItem=NSMenuItem(title:"Bearbeiten",action:nil,keyEquivalent:"");editItem.submenu=editMenu;menu.addItem(editItem)
        NSApp.mainMenu = menu
        window = NSWindow(contentRect: NSRect(x:0,y:0,width:1180,height:840),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.title = "Ablage"; window.minSize = NSSize(width:780,height:560); window.center(); window.delegate=self
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        web = WKWebView(frame: .zero, configuration:configuration); web.uiDelegate=self;web.navigationDelegate=self
        window.contentView=web
        web.loadHTMLString("<body style='background:#f4f5ef;color:#285c45;font:20px -apple-system;padding:80px'><h1>◈ Ablage</h1><p>Deine Ablage wird vorbereitet …</p></body>",baseURL:nil)
        window.makeKeyAndOrderFront(nil);NSApp.activate(ignoringOtherApps:true)
        startBackend()
    }
    func startBackend() {
        guard let resources=Bundle.main.resourceURL else { fail("App-Ressourcen fehlen."); return }
        let process=Process(); process.executableURL=resources.appendingPathComponent("backend/ablage-server")
        process.arguments=["--no-browser","--port","0"]
        var env=ProcessInfo.processInfo.environment
        env["ABLAGE_DATA_DIR"]=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Ablage").path
        process.environment=env
        let pipe=Pipe();process.standardOutput=pipe
        let logDir=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Ablage")
        try? FileManager.default.createDirectory(at:logDir,withIntermediateDirectories:true)
        let log=logDir.appendingPathComponent("backend.log")
        if !FileManager.default.fileExists(atPath:log.path) {FileManager.default.createFile(atPath:log.path,contents:nil)}
        if let handle=try? FileHandle(forWritingTo:log) {handle.seekToEndOfFile();process.standardError=handle}
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data=handle.availableData
            guard !data.isEmpty else {handle.readabilityHandler=nil;return}
            DispatchQueue.main.async {
                guard let self=self else{return};self.output.append(data)
                guard !self.started,let line=String(data:self.output,encoding:.utf8)?.components(separatedBy:"\n").first,
                      let json=line.data(using:.utf8),let obj=(try? JSONSerialization.jsonObject(with:json)) as? [String:String],
                      let value=obj["url"],let url=URL(string:value),url.host=="127.0.0.1" else{return}
                self.started=true;self.startupTimer?.invalidate();self.serviceURL=url;self.web.load(URLRequest(url:url))
            }
        }
        process.terminationHandler = { [weak self] p in
            DispatchQueue.main.async {guard let self=self,!self.stopping else{return};self.fail("Der lokale Dienst wurde beendet (\(p.terminationStatus)). Bitte öffne Ablage erneut.")}
        }
        backend=process
        do {try process.run()} catch {fail("Der lokale Dienst konnte nicht starten: \(error.localizedDescription)");return}
        startupTimer=Timer.scheduledTimer(withTimeInterval:30,repeats:false) { [weak self] _ in
            guard let self=self,!self.started else{return};self.fail("Der Start dauert zu lange. Bitte öffne Ablage erneut.")
        }
    }
    func fail(_ message:String) {
        startupTimer?.invalidate()
        let alert=NSAlert();alert.messageText="Ablage konnte nicht starten";alert.informativeText=message;alert.runModal()
    }
    @objc func about() {NSApp.orderFrontStandardAboutPanel(options:[.applicationName:"Ablage",.applicationVersion:"0.2.0",.credits:NSAttributedString(string:"Dateien prüfen und in vorhandenen Cloud-Ordnern ablegen. Alle Analysen laufen lokal.")])}
    @objc func openBrowser() {if let url=serviceURL {NSWorkspace.shared.open(url)}}
    func webView(_ webView:WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ([URL]?)->Void) {
        let panel=NSOpenPanel();panel.canChooseDirectories=false;panel.canChooseFiles=true;panel.allowsMultipleSelection=parameters.allowsMultipleSelection
        panel.beginSheetModal(for:window) {response in completionHandler(response == .OK ? panel.urls:nil)}
    }
    func webView(_ webView:WKWebView,decidePolicyFor navigationAction:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void) {
        guard let url=navigationAction.request.url else{decisionHandler(.cancel);return}
        if url.scheme=="about" || (url.host=="127.0.0.1" && url.port==serviceURL?.port) {decisionHandler(.allow)} else {decisionHandler(.cancel)}
    }
    func windowShouldClose(_ sender:NSWindow)->Bool {NSApp.terminate(nil);return false}
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        guard started else{return .terminateNow}
        web.evaluateJavaScript("typeof busy !== 'undefined' && busy") {value,_ in
            if value as? Bool == true {
                let a=NSAlert();a.messageText="Dateien werden gerade bearbeitet";a.informativeText="Bitte warte, bis die Verarbeitung abgeschlossen ist.";a.runModal();sender.reply(toApplicationShouldTerminate:false)
            } else {sender.reply(toApplicationShouldTerminate:true)}
        }
        return .terminateLater
    }
    func applicationWillTerminate(_ notification:Notification) {stopping=true;startupTimer?.invalidate();if backend?.isRunning==true {backend?.terminate()}}
}
let app=NSApplication.shared
let delegate=AppDelegate();app.delegate=delegate;app.setActivationPolicy(.regular);app.run()
