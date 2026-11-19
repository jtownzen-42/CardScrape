package com.cardscrape.app.ui

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.cardscrape.app.data.api.CardScrapeApiClient
import com.cardscrape.app.data.local.SettingsStore
import com.cardscrape.app.data.local.VaultRepository
import com.cardscrape.app.data.model.CaptureSlotResult
import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.GradeEstimateRequest
import com.cardscrape.app.data.model.GradeEstimateResponse
import com.cardscrape.app.data.model.MarketCompsRequest
import com.cardscrape.app.data.model.MarketCompsResponse
import com.cardscrape.app.data.model.ProviderStatus
import com.cardscrape.app.data.model.RoiRequest
import com.cardscrape.app.data.model.RoiResponse
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.data.model.TokenUpdateRequest
import com.cardscrape.app.data.model.UserFeeSettings
import com.cardscrape.app.data.model.VaultCardRecord
import com.cardscrape.app.vision.CardGeometryProcessor
import com.cardscrape.app.vision.CardOcrScanner
import com.cardscrape.app.vision.CenteringCalculator
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class ScanSlot(val label: String) {
    FRONT("Front"),
    BACK("Back"),
    RAKING("Raking Light"),
}

data class CardScrapeUiState(
    val activeSlot: ScanSlot = ScanSlot.FRONT,
    val frontCapture: CaptureSlotResult? = null,
    val backCapture: CaptureSlotResult? = null,
    val rakingCapture: CaptureSlotResult? = null,
    val isBusy: Boolean = false,
    val statusMessage: String? = null,

    // Active card analysis state
    val editingVaultId: Long = 0L,
    val identity: CardIdentity = CardIdentity(),
    val identifyWarnings: List<String> = emptyList(),
    val centering: CenteringInput = CenteringInput(),
    val defects: DefectInputs = DefectInputs(),
    val gradeEstimate: GradeEstimateResponse = CenteringCalculator.estimateGradeOffline(
        CenteringInput(),
        DefectInputs(),
    ),
    val marketComps: MarketCompsResponse? = null,
    val manualRawPrice: String = "",
    val manualPsa9Price: String = "",
    val manualPsa10Price: String = "",
    val roiResponse: RoiResponse? = null,
    val cardNotes: String = "",

    // Vault & settings state
    val vaultCards: List<VaultCardRecord> = emptyList(),
    val vaultSportFilter: Sport? = null,
    val feeSettings: UserFeeSettings = UserFeeSettings(),
    val providerStatuses: List<ProviderStatus> = emptyList(),
    val backendConnectionStatus: String? = null,
)

class CardScrapeViewModel(application: Application) : AndroidViewModel(application) {

    private val settingsStore = SettingsStore(application)
    private val vaultRepo = VaultRepository(application)
    private val apiClient = CardScrapeApiClient()

    private val _uiState = MutableStateFlow(
        CardScrapeUiState(
            feeSettings = settingsStore.load(),
            vaultCards = vaultRepo.getAllCards(),
        )
    )
    val uiState: StateFlow<CardScrapeUiState> = _uiState.asStateFlow()

    init {
        refreshProviders()
    }

    fun selectScanSlot(slot: ScanSlot) {
        _uiState.update { it.copy(activeSlot = slot) }
    }

    fun clearCurrentScan() {
        _uiState.update {
            it.copy(
                activeSlot = ScanSlot.FRONT,
                frontCapture = null,
                backCapture = null,
                rakingCapture = null,
                editingVaultId = 0L,
                identity = CardIdentity(),
                identifyWarnings = emptyList(),
                centering = CenteringInput(),
                defects = DefectInputs(),
                gradeEstimate = CenteringCalculator.estimateGradeOffline(CenteringInput(), DefectInputs()),
                marketComps = null,
                manualRawPrice = "",
                manualPsa9Price = "",
                manualPsa10Price = "",
                roiResponse = null,
                cardNotes = "",
                statusMessage = null,
            )
        }
    }

    fun processBitmapForActiveSlot(bitmap: Bitmap) {
        val slot = _uiState.value.activeSlot
        viewModelScope.launch {
            _uiState.update { it.copy(isBusy = true, statusMessage = "Warping card & running ML Kit OCR...") }
            val processed = withContext(Dispatchers.Default) {
                CardGeometryProcessor.processCardBitmap(
                    getApplication(),
                    CardGeometryProcessor.scaleDownIfNeeded(bitmap),
                    slot.name.lowercase(),
                )
            }
            val ocr = CardOcrScanner.scanBitmap(processed.flattenedBitmap)
            val result = CaptureSlotResult(
                imagePath = processed.savedFilePath,
                ocrText = ocr.fullText,
                detectedCert = ocr.detectedCertNumber,
                sharpnessScore = processed.sharpnessScore,
                glareRatio = processed.glareRatio,
                perspectiveWarped = processed.perspectiveWarped,
                cornerCropPaths = processed.cornerCropPaths,
                estimatedLeftPct = processed.estimatedLeftPct,
                estimatedTopPct = processed.estimatedTopPct,
            )

            _uiState.update { state ->
                val updated = when (slot) {
                    ScanSlot.FRONT -> state.copy(
                        frontCapture = result,
                        centering = state.centering.copy(
                            frontLeftPct = result.estimatedLeftPct,
                            frontTopPct = result.estimatedTopPct,
                        ),
                        activeSlot = if (state.backCapture == null) ScanSlot.BACK else slot,
                    )
                    ScanSlot.BACK -> state.copy(
                        backCapture = result,
                        centering = state.centering.copy(
                            backLeftPct = result.estimatedLeftPct,
                            backTopPct = result.estimatedTopPct,
                            hasBackMeasurement = true,
                        ),
                    )
                    ScanSlot.RAKING -> state.copy(
                        rakingCapture = result,
                        defects = state.defects.copy(hasRakingLight = true),
                    )
                }
                val newGrade = CenteringCalculator.estimateGradeOffline(updated.centering, updated.defects)
                updated.copy(
                    isBusy = false,
                    gradeEstimate = newGrade,
                    statusMessage = "${slot.label} captured (sharpness ${"%.0f".format(result.sharpnessScore)}, est L/R ${CenteringCalculator.formatSplit(result.estimatedLeftPct)})",
                )
            }
        }
    }

    fun processUriForActiveSlot(uri: Uri) {
        viewModelScope.launch {
            val bitmap = withContext(Dispatchers.IO) {
                CardGeometryProcessor.loadBitmapFromUri(getApplication(), uri)
            }
            if (bitmap == null) {
                _uiState.update { it.copy(statusMessage = "Could not load selected image.") }
                return@launch
            }
            processBitmapForActiveSlot(bitmap)
        }
    }

    fun analyzeCurrentScan(onReadyForDetail: () -> Unit) {
        val state = _uiState.value
        val front = state.frontCapture
        val back = state.backCapture
        val combinedOcr = listOfNotNull(front?.ocrText, back?.ocrText)
            .filter { it.isNotBlank() }
            .joinToString("\n---\n")
        val cert = front?.detectedCert ?: back?.detectedCert
        val baseUrl = state.feeSettings.backendUrl

        viewModelScope.launch {
            _uiState.update { it.copy(isBusy = true, statusMessage = "Identifying card & estimating grade...") }

            val idResult = apiClient.identify(
                baseUrl = baseUrl,
                ocrText = combinedOcr,
                slabCert = cert,
                frontImagePath = front?.imagePath,
                backImagePath = back?.imagePath,
            )

            val (identity, warnings) = idResult.fold(
                onSuccess = { it.identity to it.warnings },
                onFailure = { err ->
                    CenteringCalculator.parseOcrOffline(combinedOcr, cert) to listOf(
                        "Backend offline (${err.message}); using on-device OCR & centering calculator."
                    )
                },
            )

            val centering = state.centering.copy(hasBackMeasurement = back != null)
            val defects = state.defects.copy(hasRakingLight = state.rakingCapture != null)

            val gradeResult = apiClient.estimateGrade(
                baseUrl,
                GradeEstimateRequest(centering, defects),
            ).getOrElse {
                CenteringCalculator.estimateGradeOffline(centering, defects)
            }

            _uiState.update {
                it.copy(
                    isBusy = false,
                    editingVaultId = 0L,
                    identity = identity,
                    identifyWarnings = warnings,
                    centering = centering,
                    defects = defects,
                    gradeEstimate = gradeResult,
                    statusMessage = null,
                )
            }
            fetchMarketComps()
            onReadyForDetail()
        }
    }

    fun updateIdentity(transform: (CardIdentity) -> CardIdentity) {
        _uiState.update { it.copy(identity = transform(it.identity)) }
    }

    fun updateCenteringAndDefects(
        centering: CenteringInput = _uiState.value.centering,
        defects: DefectInputs = _uiState.value.defects,
    ) {
        val estimate = CenteringCalculator.estimateGradeOffline(centering, defects)
        _uiState.update {
            it.copy(
                centering = centering,
                defects = defects,
                gradeEstimate = estimate,
            )
        }
        recalculateRoi()
    }

    fun fetchMarketComps() {
        val state = _uiState.value
        val baseUrl = state.feeSettings.backendUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isBusy = true) }
            val result = apiClient.fetchComps(
                baseUrl,
                MarketCompsRequest(identity = state.identity, includeActive = true, includeSold = true),
            )
            val comps = result.getOrElse {
                val links = CenteringCalculator.buildFreeDeepLinks(state.identity)
                val baseQ = CenteringCalculator.buildBaseQuery(state.identity)
                MarketCompsResponse(
                    queryRaw = "$baseQ -PSA -BGS -SGC",
                    queryGraded = "$baseQ PSA 10",
                    deepLinks = links,
                    sourcesUsed = listOf("on_device_deep_links"),
                    warnings = listOf("Backend unreachable — use 130point / eBay Sold links or enter comps manually."),
                )
            }
            _uiState.update { cur ->
                val rawStr = cur.manualRawPrice.ifBlank { comps.stats.rawSoldMedian?.toString() ?: "" }
                val psa9Str = cur.manualPsa9Price.ifBlank { comps.stats.gradedSoldMedians["PSA_9"]?.toString() ?: "" }
                val psa10Str = cur.manualPsa10Price.ifBlank { comps.stats.gradedSoldMedians["PSA_10"]?.toString() ?: "" }
                cur.copy(
                    isBusy = false,
                    marketComps = comps,
                    manualRawPrice = rawStr,
                    manualPsa9Price = psa9Str,
                    manualPsa10Price = psa10Str,
                )
            }
            recalculateRoi()
        }
    }

    fun updateManualPrices(raw: String, psa9: String, psa10: String) {
        _uiState.update {
            it.copy(manualRawPrice = raw, manualPsa9Price = psa9, manualPsa10Price = psa10)
        }
        recalculateRoi()
    }

    fun updateNotes(notes: String) {
        _uiState.update { it.copy(cardNotes = notes) }
    }

    fun runAiCornerInspection() {
        val state = _uiState.value
        val baseUrl = state.feeSettings.backendUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isBusy = true, statusMessage = "Inspecting corners & surface via backend...") }
            val result = apiClient.inspectImages(
                baseUrl = baseUrl,
                frontLeftPct = state.centering.frontLeftPct,
                frontTopPct = state.centering.frontTopPct,
                backLeftPct = state.centering.backLeftPct,
                backTopPct = state.centering.backTopPct,
                hasBackMeasurement = state.centering.hasBackMeasurement,
                hasRakingLight = state.defects.hasRakingLight,
                frontImagePath = state.frontCapture?.imagePath,
                backImagePath = state.backCapture?.imagePath,
                cornerCropPaths = state.frontCapture?.cornerCropPaths ?: emptyList(),
            )
            result.fold(
                onSuccess = { resp ->
                    _uiState.update {
                        it.copy(
                            isBusy = false,
                            defects = it.defects.copy(
                                cornersScore = resp.cornersScore,
                                edgesScore = resp.edgesScore,
                                surfaceScore = resp.surfaceScore,
                                detectedIssues = resp.notes,
                            ),
                            gradeEstimate = resp,
                            statusMessage = "AI corner/surface inspection complete",
                        )
                    }
                    recalculateRoi()
                },
                onFailure = { err ->
                    _uiState.update {
                        it.copy(
                            isBusy = false,
                            statusMessage = "Backend unreachable (${err.message}); adjust corner/edge/surface sliders using the 2x2 loupe.",
                        )
                    }
                },
            )
        }
    }

    fun buildVaultCsv(): String {
        val header = "Sport,Player,Year,Maker,Set,CardNumber,Parallel,ProjectedPSA,RawUSD,PSA9USD,PSA10USD,EVAdvantageUSD,Verdict,Notes"
        fun esc(s: String): String = "\"${s.replace("\"", "\"\"")}\""
        val rows = _uiState.value.vaultCards.map { c ->
            listOf(
                c.identity.sport.name,
                esc(c.identity.playerName),
                c.identity.year?.toString() ?: "",
                esc(c.identity.maker),
                esc(c.identity.setName),
                esc(c.identity.cardNumber),
                esc(c.identity.parallel),
                c.projectedPsaGrade.toString(),
                c.rawValueUsd?.let { "%.2f".format(it) } ?: "",
                c.psa9ValueUsd?.let { "%.2f".format(it) } ?: "",
                c.psa10ValueUsd?.let { "%.2f".format(it) } ?: "",
                c.gradingAdvantageUsd?.let { "%.2f".format(it) } ?: "",
                c.verdict,
                esc(c.notes),
            ).joinToString(",")
        }
        return (listOf(header) + rows).joinToString("\n")
    }

    fun recalculateRoi() {
        val state = _uiState.value
        val rawVal = state.manualRawPrice.toDoubleOrNull() ?: state.marketComps?.stats?.rawSoldMedian
        val gradedMap = buildMap<String, Double> {
            state.marketComps?.stats?.gradedSoldMedians?.forEach { (k, v) -> put(k, v) }
            state.manualPsa9Price.toDoubleOrNull()?.let { put("PSA_9", it) }
            state.manualPsa10Price.toDoubleOrNull()?.let { put("PSA_10", it) }
        }
        val feeSettings = state.feeSettings
        val customFees = settingsStore.toCustomFees(feeSettings)

        val offlineRoi = CenteringCalculator.evaluateRoiOffline(
            probabilities = state.gradeEstimate.gradeProbabilities,
            rawValueUsd = rawVal,
            gradedValuesUsd = gradedMap,
            sellingFeePct = feeSettings.sellingFeePct,
            personalCollectionHold = feeSettings.personalCollectionHold,
            shippingTotalUsd = feeSettings.shippingTotal,
            batchSize = feeSettings.batchSize,
            fees = customFees,
        )
        _uiState.update { it.copy(roiResponse = offlineRoi) }

        if (rawVal != null && gradedMap.isNotEmpty()) {
            viewModelScope.launch {
                val remote = apiClient.evaluateRoi(
                    feeSettings.backendUrl,
                    RoiRequest(
                        gradeProbabilities = state.gradeEstimate.gradeProbabilities,
                        rawValueUsd = rawVal,
                        gradedValuesUsd = gradedMap,
                        sellingFeePct = feeSettings.sellingFeePct,
                        personalCollectionHold = feeSettings.personalCollectionHold,
                        shippingTotalUsd = feeSettings.shippingTotal,
                        batchSize = feeSettings.batchSize,
                        customFees = customFees,
                    ),
                )
                remote.onSuccess { res -> _uiState.update { it.copy(roiResponse = res) } }
            }
        }
    }

    fun saveCurrentToVault() {
        val state = _uiState.value
        val record = VaultCardRecord(
            id = state.editingVaultId,
            identity = state.identity,
            frontImagePath = state.frontCapture?.imagePath,
            backImagePath = state.backCapture?.imagePath,
            rakingImagePath = state.rakingCapture?.imagePath,
            centering = state.centering,
            defects = state.defects,
            projectedPsaGrade = state.gradeEstimate.projectedPsaGrade,
            rawValueUsd = state.manualRawPrice.toDoubleOrNull(),
            psa9ValueUsd = state.manualPsa9Price.toDoubleOrNull(),
            psa10ValueUsd = state.manualPsa10Price.toDoubleOrNull(),
            verdict = state.roiResponse?.verdict ?: "INSUFFICIENT_COMPS",
            gradingAdvantageUsd = state.roiResponse?.bestGradingAdvantageUsd,
            notes = state.cardNotes,
        )
        val savedId = vaultRepo.saveCard(record)
        _uiState.update {
            it.copy(
                editingVaultId = savedId,
                vaultCards = vaultRepo.getAllCards(),
                statusMessage = "Saved to Vault",
            )
        }
    }

    fun openVaultCard(record: VaultCardRecord, onOpenDetail: () -> Unit) {
        val estimate = CenteringCalculator.estimateGradeOffline(record.centering, record.defects)
        val comps = MarketCompsResponse(
            queryRaw = CenteringCalculator.buildBaseQuery(record.identity),
            queryGraded = "${CenteringCalculator.buildBaseQuery(record.identity)} PSA 10",
            deepLinks = CenteringCalculator.buildFreeDeepLinks(record.identity),
        )
        _uiState.update {
            it.copy(
                editingVaultId = record.id,
                identity = record.identity,
                frontCapture = record.frontImagePath?.let { p -> CaptureSlotResult(p, record.identity.rawOcrText) },
                backCapture = record.backImagePath?.let { p -> CaptureSlotResult(p, "") },
                rakingCapture = record.rakingImagePath?.let { p -> CaptureSlotResult(p, "") },
                centering = record.centering,
                defects = record.defects,
                gradeEstimate = estimate,
                marketComps = comps,
                manualRawPrice = record.rawValueUsd?.toString() ?: "",
                manualPsa9Price = record.psa9ValueUsd?.toString() ?: "",
                manualPsa10Price = record.psa10ValueUsd?.toString() ?: "",
                cardNotes = record.notes,
                identifyWarnings = emptyList(),
            )
        }
        recalculateRoi()
        onOpenDetail()
    }

    fun deleteVaultCard(id: Long) {
        vaultRepo.deleteCard(id)
        _uiState.update { it.copy(vaultCards = vaultRepo.getAllCards()) }
    }

    fun setVaultSportFilter(sport: Sport?) {
        _uiState.update { it.copy(vaultSportFilter = sport) }
    }

    fun updateFeeSettings(updated: UserFeeSettings) {
        settingsStore.save(updated)
        _uiState.update { it.copy(feeSettings = updated) }
        recalculateRoi()
    }

    fun testBackendConnection() {
        val url = _uiState.value.feeSettings.backendUrl
        viewModelScope.launch {
            _uiState.update { it.copy(backendConnectionStatus = "Testing $url ...") }
            val health = apiClient.checkHealth(url)
            health.fold(
                onSuccess = {
                    _uiState.update { it.copy(backendConnectionStatus = "Connected to CardScrape backend") }
                    refreshProviders()
                },
                onFailure = { err ->
                    _uiState.update {
                        it.copy(backendConnectionStatus = "Offline (${err.message}) — on-device $0 mode still works")
                    }
                },
            )
        }
    }

    fun refreshProviders() {
        val url = _uiState.value.feeSettings.backendUrl
        viewModelScope.launch {
            apiClient.getProviders(url).onSuccess { list ->
                _uiState.update { it.copy(providerStatuses = list) }
            }
        }
    }

    fun saveByokTokens(request: TokenUpdateRequest) {
        val url = _uiState.value.feeSettings.backendUrl
        viewModelScope.launch {
            val res = apiClient.updateTokens(url, request)
            res.fold(
                onSuccess = { list ->
                    _uiState.update {
                        it.copy(
                            providerStatuses = list,
                            backendConnectionStatus = "BYOK tokens updated on backend",
                        )
                    }
                },
                onFailure = { err ->
                    _uiState.update {
                        it.copy(backendConnectionStatus = "Failed to save tokens (${err.message})")
                    }
                },
            )
        }
    }
}
