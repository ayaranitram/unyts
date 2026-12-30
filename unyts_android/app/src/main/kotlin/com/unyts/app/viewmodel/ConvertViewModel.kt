package com.unyts.app.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.unyts.app.jni.UnytsService
import com.unyts.app.model.ConversionRecord
import com.unyts.app.model.formatResult
import com.unyts.app.model.parseNumber
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class ConvertUiState(
    val fromUnit:     String  = "",
    val fromValue:    String  = "",
    val toUnit:       String  = "",
    val toValue:      String  = "",
    val errorMessage: String  = "",
    val allUnits:     List<String> = emptyList(),
    val isLoading:    Boolean = false,
    val fvf:          Double  = 1.0,
    val density:      Double  = 0.997,  // g/cm³
    val timeoutMs:    Int     = 5000,
    val history:      List<ConversionRecord> = emptyList(),
) {
    /** True if the units and the value to convert are the same in both states. */
    fun hasSameInput(other: ConvertUiState) =
        fromUnit == other.fromUnit && toUnit == other.toUnit && fromValue == other.fromValue &&
        fvf == other.fvf && density == other.density

    /** Exchange the units. The result becomes the value to convert, if there is one. */
    fun swapped() = copy(
        fromUnit  = toUnit,
        toUnit    = fromUnit,
        fromValue = toValue.ifEmpty { fromValue },
        toValue   = if (toValue.isEmpty()) "" else fromValue,
    )
}

class ConvertViewModel(app: Application) : AndroidViewModel(app) {

    val service = UnytsService(app.applicationContext)

    private val _uiState = MutableStateFlow(ConvertUiState())
    val uiState: StateFlow<ConvertUiState> = _uiState.asStateFlow()

    init {
        // Load all unit names on a background thread.
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true) }
            val units = withContext(Dispatchers.Default) { service.allUnits }
            _uiState.update { it.copy(allUnits = units, isLoading = false) }
        }
        // Restore persisted FVF.
        viewModelScope.launch {
            service.fvfFlow.collect { fvf ->
                service.setFvf(fvf)
                _uiState.update { it.copy(fvf = fvf) }
            }
        }
        // Restore persisted density.
        viewModelScope.launch {
            service.densityFlow.collect { density ->
                service.setDensity(density)
                _uiState.update { it.copy(density = density) }
            }
        }
        // Restore persisted timeout.
        viewModelScope.launch {
            service.timeoutFlow.collect { ms ->
                service.setTimeoutMs(ms)
                _uiState.update { it.copy(timeoutMs = ms) }
            }
        }
    }

    // ── Input handlers ────────────────────────────────────────────────────────
    // The result is cleared because it does not belong to the new input.

    fun onFromUnitChange(v: String)  = _uiState.update { it.copy(fromUnit  = v, toValue = "", errorMessage = "") }
    fun onToUnitChange(v: String)    = _uiState.update { it.copy(toUnit    = v, toValue = "", errorMessage = "") }
    fun onFromValueChange(v: String) = _uiState.update { it.copy(fromValue = v, toValue = "", errorMessage = "") }

    // ── Conversion ────────────────────────────────────────────────────────────

    fun onConvert() {
        val state = _uiState.value
        val value = parseNumber(state.fromValue)
        if (value == null) {
            _uiState.update { it.copy(errorMessage = "Invalid number") }
            return
        }
        viewModelScope.launch {
            service.convert(value, state.fromUnit, state.toUnit)
                .onSuccess { result ->
                    val record = ConversionRecord(
                        fromValue = value,
                        fromUnit  = state.fromUnit,
                        toValue   = result,
                        toUnit    = state.toUnit,
                    )
                    _uiState.update {
                        val newHistory = (listOf(record) + it.history).take(50)
                        if (it.hasSameInput(state))
                            it.copy(toValue = formatResult(result), errorMessage = "", history = newHistory)
                        else  // the input changed while converting
                            it.copy(history = newHistory)
                    }
                }
                .onFailure { err ->
                    _uiState.update {
                        if (it.hasSameInput(state))
                            it.copy(toValue = "", errorMessage = err.message ?: "Conversion failed")
                        else it
                    }
                }
        }
    }

    /** Reverse conversion: uses the current result value as the new input. */
    fun onReverseConvert() {
        val state = _uiState.value
        val value = parseNumber(state.toValue) ?: return
        viewModelScope.launch {
            service.convert(value, state.toUnit, state.fromUnit)
                .onSuccess { result ->
                    _uiState.update { it.copy(fromValue = formatResult(result), errorMessage = "") }
                }
                .onFailure { err ->
                    _uiState.update { it.copy(errorMessage = err.message ?: "Conversion failed") }
                }
        }
    }

    fun onSwapUnits() {
        _uiState.update { it.swapped() }
    }

    // ── Settings ──────────────────────────────────────────────────────────────

    fun onUpdateFvf(fvf: Double) {
        viewModelScope.launch { service.persistFvf(fvf) }
        _uiState.update { it.copy(fvf = fvf, toValue = "") }
    }

    fun onUpdateDensity(density: Double) {
        viewModelScope.launch { service.persistDensity(density) }
        _uiState.update { it.copy(density = density, toValue = "") }
    }

    fun onUpdateTimeoutMs(ms: Int) {
        viewModelScope.launch { service.persistTimeoutMs(ms) }
        _uiState.update { it.copy(timeoutMs = ms) }
    }

    fun onClearHistory() {
        _uiState.update { it.copy(history = emptyList()) }
    }
}
