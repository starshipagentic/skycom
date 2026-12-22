"""Disposable Keychain capability check; no personal items or secret output."""
import json
import subprocess
from skycom.native_helpers import binary

KEYCHAIN_SOURCE = r'''import Foundation
import Security
let service = "skycom.benchmark." + UUID().uuidString
let account = "disposable-test"
let query: [String:Any] = [kSecClass as String:kSecClassGenericPassword,
    kSecAttrService as String:service,kSecAttrAccount as String:account]
let first = Data(UUID().uuidString.utf8)
let second = Data(UUID().uuidString.utf8)
var add = query;add[kSecValueData as String] = first
let added = SecItemAdd(add as CFDictionary,nil) == errSecSuccess
defer { SecItemDelete(query as CFDictionary) }
func matches(_ expected:Data) -> Bool {
    var read = query;read[kSecReturnData as String] = true;read[kSecMatchLimit as String] = kSecMatchLimitOne
    var value:CFTypeRef?
    return SecItemCopyMatching(read as CFDictionary,&value) == errSecSuccess && (value as? Data) == expected
}
let initial = added && matches(first)
let updated = initial && SecItemUpdate(query as CFDictionary,[kSecValueData as String:second] as CFDictionary) == errSecSuccess
let changed = updated && matches(second)
let deleted = SecItemDelete(query as CFDictionary) == errSecSuccess
var ignored:CFTypeRef?
let absent = SecItemCopyMatching(query as CFDictionary,&ignored) == errSecItemNotFound
let result:[String:Bool] = ["created":added,"retrieved":initial,"updated":changed,"deleted":deleted,"absent_after_cleanup":absent]
print(String(data:try! JSONSerialization.data(withJSONObject:result,options:[.sortedKeys]),encoding:.utf8)!)
'''


CHECKS = ('created','retrieved','updated','deleted','absent_after_cleanup')

def roundtrip():
    exe,digest=binary(KEYCHAIN_SOURCE,'skycom-keychain-probe')
    result=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30,check=True)
    raw=json.loads(result.stdout)
    checks={key:raw.get(key) is True for key in CHECKS}
    return dict(checks,verified=all(checks.values()),
                restored=checks['absent_after_cleanup'],fixture_source_sha256=digest,
                attribution='Direct Security.framework API; disposable random item only; no model inference or fresh-authentication claim')
