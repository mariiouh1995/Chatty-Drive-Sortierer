import Foundation

/// File uploads stay on loopback. No cookies, stored credentials or redirects.
final class NativeUploadClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    struct Transfer { let requestID:String; var data=Data() }
    var transfers:[Int:Transfer]=[:]
    var onEvent:((String,[String:Any])->Void)?
    lazy var session:URLSession = {
        let c=URLSessionConfiguration.ephemeral
        c.httpMaximumConnectionsPerHost=20
        c.httpShouldSetCookies=false;c.httpCookieStorage=nil;c.urlCredentialStorage=nil
        c.connectionProxyDictionary=[:]
        c.timeoutIntervalForRequest=60;c.timeoutIntervalForResource=3600
        return URLSession(configuration:c,delegate:self,delegateQueue:.main)
    }()
    func upload(file:URL,service:URL,token:String,requestID:String) {
        guard service.scheme=="http",service.host=="127.0.0.1",service.port != nil,
              let info=try? file.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey]),
              info.isRegularFile==true,info.isSymbolicLink != true else {
            onEvent?(requestID,["error":"Unzulässige Datei oder Verbindung"]);return
        }
        var components=URLComponents(url:service.appendingPathComponent("api/upload"),resolvingAgainstBaseURL:false)!
        components.queryItems=[URLQueryItem(name:"name",value:file.lastPathComponent)]
        var request=URLRequest(url:components.url!);request.httpMethod="POST"
        request.setValue(token,forHTTPHeaderField:"X-App-Token")
        request.setValue("application/octet-stream",forHTTPHeaderField:"Content-Type")
        let task=session.uploadTask(with:request,fromFile:file)
        transfers[task.taskIdentifier]=Transfer(requestID:requestID);task.resume()
    }
    func urlSession(_ session:URLSession,task:URLSessionTask,didSendBodyData bytesSent:Int64,totalBytesSent:Int64,totalBytesExpectedToSend:Int64) {
        if let t=transfers[task.taskIdentifier] {onEvent?(t.requestID,["loaded":totalBytesSent,"total":totalBytesExpectedToSend])}
    }
    func urlSession(_ session:URLSession,dataTask:URLSessionDataTask,didReceive data:Data) {
        guard var t=transfers[dataTask.taskIdentifier] else{return}
        if t.data.count+data.count>512*1024 {dataTask.cancel();return}
        t.data.append(data);transfers[dataTask.taskIdentifier]=t
    }
    func urlSession(_ session:URLSession,task:URLSessionTask,didCompleteWithError error:Error?) {
        guard let t=transfers.removeValue(forKey:task.taskIdentifier) else{return}
        if let error=error {onEvent?(t.requestID,["error":error.localizedDescription]);return}
        guard let response=task.response as? HTTPURLResponse,
              let value=(try? JSONSerialization.jsonObject(with:t.data)) as? [String:Any] else {
            onEvent?(t.requestID,["error":"Ungültige Serverantwort"]);return
        }
        if response.statusCode==200 {onEvent?(t.requestID,["result":value])}
        else {onEvent?(t.requestID,["error":value["error"] as? String ?? "Upload fehlgeschlagen"])}
    }
    func urlSession(_ session:URLSession,task:URLSessionTask,willPerformHTTPRedirection response:HTTPURLResponse,newRequest request:URLRequest,completionHandler:@escaping(URLRequest?)->Void) {completionHandler(nil)}
    func urlSession(_ session:URLSession,didReceive challenge:URLAuthenticationChallenge,completionHandler:@escaping(URLSession.AuthChallengeDisposition,URLCredential?)->Void) {completionHandler(.cancelAuthenticationChallenge,nil)}
}
