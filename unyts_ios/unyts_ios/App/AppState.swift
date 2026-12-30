import SwiftUI

/**
 * Global application state shared via @EnvironmentObject.
 * Holds all user-editable fields and delegates to UnytsService for conversion.
 */
@MainActor
final class AppState: ObservableObject {

    let service = UnytsService()

    // ── Conversion fields ─────────────────────────────────────────────────────
    // The result is cleared if the input changes, because it does not belong to the new input.
    @Published var fromUnit:     String = "" { didSet { if fromUnit  != oldValue { toValue = "" } } }
    @Published var fromValue:    String = "" { didSet { if fromValue != oldValue { toValue = "" } } }
    @Published var toUnit:       String = "" { didSet { if toUnit    != oldValue { toValue = "" } } }
    @Published var toValue:      String = ""
    @Published var errorMessage: String = ""

    // ── Conversion history ────────────────────────────────────────────────────
    @Published var history: [ConversionRecord] = []

    // ── Persisted settings ────────────────────────────────────────────────────
    @AppStorage("fvf")       private var storedFvf:       Double = 1.0
    @AppStorage("density")   private var storedDensity:   Double = 0.997  // g/cm³
    @AppStorage("timeoutMs") private var storedTimeoutMs: Int    = 5000

    var fvf: Double {
        get { storedFvf }
        set { storedFvf = newValue; service.fvf = newValue; toValue = "" }
    }

    var density: Double {
        get { storedDensity }
        set { storedDensity = newValue; service.density = newValue; toValue = "" }
    }

    var timeoutMs: Int {
        get { storedTimeoutMs }
        set { storedTimeoutMs = newValue; service.timeoutMs = newValue }
    }

    init() {
        // Restore persisted settings into the native context.
        service.fvf       = storedFvf
        service.density   = storedDensity
        service.timeoutMs = storedTimeoutMs
    }

    // ── Actions ───────────────────────────────────────────────────────────────

    func convert() {
        guard let value = parseNumber(fromValue) else {
            errorMessage = "Invalid number"
            return
        }
        switch service.convert(value: value, from: fromUnit, to: toUnit) {
        case .success(let result):
            toValue      = formatResult(result)
            errorMessage = ""
            history.insert(
                ConversionRecord(id: UUID(), fromValue: value, fromUnit: fromUnit,
                                 toValue: result, toUnit: toUnit, date: Date()),
                at: 0
            )
            if history.count > 50 { history = Array(history.prefix(50)) }
        case .failure(let error):
            toValue      = ""
            errorMessage = error.localizedDescription
        }
    }

    func swapUnits() {
        let (unit, value, result) = (fromUnit, fromValue, toValue)
        fromUnit = toUnit
        toUnit   = unit
        // The result becomes the value to convert, if there is one. It is set at the
        // end because the changes of the input clear it.
        if !result.isEmpty {
            fromValue = result
            toValue   = value
        }
    }

    func clearHistory() { history.removeAll() }

    // ── Helpers ───────────────────────────────────────────────────────────────

    private func formatResult(_ value: Double) -> String {
        if value.truncatingRemainder(dividingBy: 1) == 0, abs(value) < 1e15 {
            return String(Int64(value))
        }
        return String(format: "%.8g", value)
    }
}
