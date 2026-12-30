import XCTest
@testable import unyts_ios

@MainActor
final class AppStateTests: XCTestCase {

    private func converted() -> AppState {
        let state = AppState()
        state.fromUnit  = "km"
        state.toUnit    = "m"
        state.fromValue = "2"
        state.convert()
        XCTAssertEqual(state.toValue, "2000")
        return state
    }

    func testDecimalCommaIsReadOnlyInTheRegionsThatUseIt() {
        XCTAssertEqual(parseNumber("1,5", separator: ","), 1.5)
        XCTAssertEqual(parseNumber("1.5", separator: ","), 1.5)
        XCTAssertEqual(parseNumber(" -40,5 ", separator: ","), -40.5)
        XCTAssertNil(parseNumber("1,234", separator: "."))
        XCTAssertNil(parseNumber("1.234,5", separator: ","))
        XCTAssertNil(parseNumber("", separator: ","))
    }

    func testResultIsClearedWhenTheInputChanges() {
        var state = converted()
        state.toUnit = "ft"
        XCTAssertEqual(state.toValue, "")
        state = converted()
        state.fromUnit = "ft"
        XCTAssertEqual(state.toValue, "")
        state = converted()
        state.fromValue = "3"
        XCTAssertEqual(state.toValue, "")
    }

    func testSwap() {
        let state = converted()
        state.swapUnits()
        XCTAssertEqual([state.fromUnit, state.fromValue, state.toUnit, state.toValue], ["m", "2000", "km", "2"])
        state.toUnit = "ft"
        state.swapUnits()
        XCTAssertEqual([state.fromUnit, state.fromValue, state.toUnit, state.toValue], ["ft", "2000", "m", ""])
    }
}
