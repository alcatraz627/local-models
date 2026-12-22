// The field that has the cursor in another app: which kind it is and what is selected in it, as that app tells macOS.
// Nothing is copied and no key is pressed. Password fields share nothing.

import AppKit
import ApplicationServices

enum Field {
    static let most = 5000                  // letters of a selection

    static func read(_ app: NSRunningApplication) -> [String: String] {
        var out = ["app": app.bundleIdentifier ?? ""]
        let program = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(program, 0.4)
        guard let found = value(program, kAXFocusedUIElementAttribute), CFGetTypeID(found) == AXUIElementGetTypeID() else { return out }
        let e = found as! AXUIElement
        AXUIElementSetMessagingTimeout(e, 0.4)
        for (name, key) in [("role", kAXRoleAttribute), ("subrole", kAXSubroleAttribute), ("label", kAXDescriptionAttribute), ("identifier", kAXIdentifierAttribute)] {
            if let words = value(e, key) as? String { out[name] = String(words.prefix(200)) }
        }
        if out["subrole"] != kAXSecureTextFieldSubrole, let words = value(e, kAXSelectedTextAttribute) as? String, !words.isEmpty { out["selected"] = String(words.prefix(most)) }
        return out
    }

    /// Whether return would submit what has the cursor now: a box of one line.
    static func oneLine(_ app: NSRunningApplication?) -> Bool {
        guard let app, let found = value(AXUIElementCreateApplication(app.processIdentifier), kAXFocusedUIElementAttribute), CFGetTypeID(found) == AXUIElementGetTypeID() else { return false }
        let e = found as! AXUIElement
        AXUIElementSetMessagingTimeout(e, 0.4)
        return [kAXTextFieldRole, kAXComboBoxRole].contains(value(e, kAXRoleAttribute) as? String ?? "")
    }

    private static func value(_ e: AXUIElement, _ key: String) -> CFTypeRef? {
        var got: CFTypeRef?
        return AXUIElementCopyAttributeValue(e, key as CFString, &got) == .success ? got : nil
    }
}
