import Foundation
@main struct NativeUploadTest {
    static func main() {
        let client=NativeUploadClient();var finished=0;var errors:[String]=[]
        let base=URL(string:CommandLine.arguments[1])!;let folder=URL(fileURLWithPath:CommandLine.arguments[2])
        let token=ProcessInfo.processInfo.environment["ABLAGE_TEST_TOKEN"]!
        client.onEvent={ id,event in
            if let error=event["error"] as? String {errors.append(error);finished+=1}
            if event["result"] != nil {finished+=1}
        }
        for i in 0..<20 {client.upload(file:folder.appendingPathComponent("native-\(i).txt"),service:base,token:token,requestID:String(i))}
        let deadline=Date().addingTimeInterval(30)
        while finished<20 && Date()<deadline {_ = RunLoop.main.run(mode:.default,before:Date().addingTimeInterval(0.05))}
        guard finished==20,errors.isEmpty else {fputs("Native Uploads: \(finished)/20, Fehler: \(errors)\n",stderr);exit(1)}
        print("Native URLSession: 20 Uploads erfolgreich")
    }
}
