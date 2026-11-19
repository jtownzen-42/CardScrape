package com.cardscrape.app.ui

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.cardscrape.app.data.api.CardScrapeApiClient
import com.cardscrape.app.data.local.SettingsStore
import com.cardscrape.app.data.local.VaultRepository
import com.cardscrape.app.data.model.BetaFeedbackRequest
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
import com.cardscrape.app.vision.NormalizedGuideRect
import com.cardscrape.app.vision.TcdbLinkHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class ScanSlot(
    val shortLabel: String,
    val promptTitle: String,
    val promptHint: String,
    val isCorner: Boolean,
    val isRequired: Boolean,
    val recommendedZoom: Float,
) {
    FRONT(
        shortLabel = "Front",
        promptTitle = "1/6 • Full Front",
        promptHint = "Hold flat (~12-16 in) at 2x zoom until Level & Sharp turn green",
        isCorner = false,
        isRequired = true,
        recommendedZoom = 2.0f,
    ),
    BACK(
        shortLabel = "Back",
        promptTitle = "2/6 • Full Back",
        promptHint = "Flip card over — captures card #, year, maker & back centering",
        isCorner = false,
        isRequired = true,
        recommendedZoom = 2.0f,
    ),
    CORNER_TL(
        shortLabel = "TL",
        promptTitle = "3/6 • Top-Left Corner",
        promptHint = "Align top-left card corner inside the ┏ bracket",
        isCorner = true,
        isRequired = true,
        recommendedZoom = 3.0f,
    ),
    CORNER_TR(
        shortLabel = "TR",
        promptTitle = "4/6 • Top-Right Corner",
        promptHint = "Align top-right card corner inside the ┓ bracket",
        isCorner = true,
        isRequired = true,
        recommendedZoom = 3.0f,
    ),
    CORNER_BL(
        shortLabel = "BL",
        promptTitle = "5/6 • Bottom-Left Corner",
        promptHint = "Align bottom-left card corner inside the ┗ bracket",
        isCorner = true,
        isRequired = true,
        recommendedZoom = 3.0f,
    ),
    CORNER_BR(
        shortLabel = "BR",
        promptTitle = "6/6 • Bottom-Right Corner",
        promptHint = "Align bottom-right card corner inside the ┛ bracket",
        isCorner = true,
        isRequired = true,
        recommendedZoom = 3.0f,
    ),
    RAKING(
        shortLabel = "Surface",
        promptTitle = "Bonus • 15° Surface Glare Check",
        promptHint = "Optional: tilt phone ~15° to reveal refractor scratches & dimples",
        isCorner = false,
        isRequired = false,
        recommendedZoom = 2.0f,
    ),
}

data class CardScrapeUiState(
    val activeSlot: ScanSlot = ScanSlot.FRONT,
    val selectedZoomRatio: Float = 2.0f,
    val frontCapture: CaptureSlotResult? = null,
    val backCapture: CaptureSlotResult? = null,
    val cornerTlCapture: CaptureSlotResult? = null,
    val cornerTrCapture: CaptureSlotResult? = null,
    val cornerBlCapture: CaptureSlotResult? = null,
    val cornerBrCapture: CaptureSlotResult? = null,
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

    // Beta tester feedback state
    val initialPredictedIdentity: CardIdentity = CardIdentity(),
    val betaCropStatus: String = "CLEAN",
    val betaKnownSlabGrade: String = "RAW",
    val betaDefectTags: Set<String> = emptySet(),
    val betaVerdictAgreement: String = "AGREE",
    val queuedBetaCount: Int = 0,
) {
    fun captureFor(slot: ScanSlot): CaptureSlotResult? = when (slot) {
        ScanSlot.FRONT -> frontCapture
        ScanSlot.BACK -> backCapture
        ScanSlot.CORNER_TL -> cornerTlCapture
        ScanSlot.CORNER_TR -> cornerTrCapture
        ScanSlot.CORNER_BL -> cornerBlCapture
        ScanSlot.CORNER_BR -> cornerBrCapture
        ScanSlot.RAKING -> rakingCapture
    }

    val requiredCompletedCount: Int
        get() = ScanSlot.entries.count { it.isRequired && captureFor(it) != null }

    val allRequiredCaptured: Boolean
        get() = requiredCompletedCount == ScanSlot.entries.count { it.isRequired }

    /**
     * Preferred 4 corner images in [TL, TR, BL, BR] order: uses dedicated macro shots
     * whenever captured, falling back to full-card corner slices if missing.
     */
    val bestCornerPathsInDisplayOrder: List<String?>
        get() {
            val autoCrops = frontCapture?.cornerCropPaths ?: emptyList()
            // autoCrops order from sliceCornerCrops is [tl, tr, br, bl]
            return listOf(
                cornerTlCapture?.imagePath ?: autoCrops.getOrNull(0),
                cornerTrCapture?.imagePath ?: autoCrops.getOrNull(1),
                cornerBlCapture?.imagePath ?: autoCrops.getOrNull(3),
                cornerBrCapture?.imagePath ?: autoCrops.getOrNull(2),
            )
        }
}

class CardScrapeViewModel(application: Application) : AndroidViewModel(application) {

    private val settingsStore = SettingsStore(application)
    private val vaultRepo = VaultRepository(application)
    private val apiClient = CardScrapeApiClient()

    private val _uiState = MutableStateFlow(
        CardScrapeUiState(
            feeSettings = settingsStore.load(),
            vaultCards = vaultRepo.getAllCards(),
            queuedBetaCount = vaultRepo.getQueuedBetaCount(),
        )
    )
    val uiState: StateFlow<CardScrapeUiState> = _uiState.asStateFlow()

    init {
        refreshProviders()
    }

    fun selectScanSlot(slot: ScanSlot) {
        _uiState.update { it.copy(activeSlot = slot) }
    }

    fun setSelectedZoomRatio(ratio: Float) {
        _uiState.update { it.copy(selectedZoomRatio = ratio) }
    }

    fun clearCurrentScan() {
        _uiState.update {
            it.copy(
                activeSlot = ScanSlot.FRONT,
                frontCapture = null,
                backCapture = null,
                cornerTlCapture = null,
                cornerTrCapture = null,
                cornerBlCapture = null,
                cornerBrCapture = null,
                rakingCapture = null,
                editingVaultId = 0L,
                identity = CardIdentity(),
                initialPredictedIdentity = CardIdentity(),
                betaCropStatus = "CLEAN",
                betaKnownSlabGrade = "RAW",
                betaDefectTags = emptySet(),
                betaVerdictAgreement = "AGREE",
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

    fun processBitmapForActiveSlot(
        bitmap: Bitmap,
        guideRect: NormalizedGuideRect? = null,
    ) {
        val slot = _uiState.value.activeSlot
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    isBusy = true,
                    statusMessage = if (slot.isCorner) {
                        "Saving high-res ${slot.shortLabel} corner macro..."
                    } else {
                        "Flattening ${slot.shortLabel} & running ML Kit OCR..."
                    },
                )
            }

            val processed = withContext(Dispatchers.Default) {
                if (slot.isCorner) {
                    CardGeometryProcessor.processCornerMacroBitmap(
                        getApplication(),
                        bitmap,
                        slot.name.lowercase(),
                        guideRect = guideRect,
                    )
                } else {
                    CardGeometryProcessor.processCardBitmap(
                        getApplication(),
                        CardGeometryProcessor.scaleDownIfNeeded(bitmap),
                        slot.name.lowercase(),
                        guideRect = guideRect,
                    )
                }
            }

            val ocrText: String
            val certNum: String?
            if (slot == ScanSlot.FRONT || slot == ScanSlot.BACK) {
                val ocr = CardOcrScanner.scanBitmap(processed.flattenedBitmap)
                ocrText = ocr.fullText
                certNum = ocr.detectedCertNumber
            } else {
                ocrText = ""
                certNum = null
            }

            val result = CaptureSlotResult(
                imagePath = processed.savedFilePath,
                ocrText = ocrText,
                detectedCert = certNum,
                sharpnessScore = processed.sharpnessScore,
                glareRatio = processed.glareRatio,
                perspectiveWarped = processed.perspectiveWarped,
                cornerCropPaths = processed.cornerCropPaths,
                estimatedLeftPct = processed.estimatedLeftPct,
                estimatedTopPct = processed.estimatedTopPct,
            )

            _uiState.update { state ->
                val withSlot = when (slot) {
                    ScanSlot.FRONT -> state.copy(
                        frontCapture = result,
                        centering = state.centering.copy(
                            frontLeftPct = result.estimatedLeftPct,
                            frontTopPct = result.estimatedTopPct,
                        ),
                    )
                    ScanSlot.BACK -> state.copy(
                        backCapture = result,
                        centering = state.centering.copy(
                            backLeftPct = result.estimatedLeftPct,
                            backTopPct = result.estimatedTopPct,
                            hasBackMeasurement = true,
                        ),
                    )
                    ScanSlot.CORNER_TL -> state.copy(cornerTlCapture = result)
                    ScanSlot.CORNER_TR -> state.copy(cornerTrCapture = result)
                    ScanSlot.CORNER_BL -> state.copy(cornerBlCapture = result)
                    ScanSlot.CORNER_BR -> state.copy(cornerBrCapture = result)
                    ScanSlot.RAKING -> state.copy(
                        rakingCapture = result,
                        defects = state.defects.copy(hasRakingLight = true),
                    )
                }

                // Auto-advance to the next uncaptured required shot
                val nextSlot = ScanSlot.entries.firstOrNull { s ->
                    s.isRequired && withSlot.captureFor(s) == null
                } ?: slot

                val newGrade = CenteringCalculator.estimateGradeOffline(withSlot.centering, withSlot.defects)
                val glareWarn = if (result.glareRatio > 0.08) " • Glare high, try lower EV" else ""
                val msg = if (slot.isCorner) {
                    "${slot.shortLabel} corner saved (sharpness ${"%.0f".format(result.sharpnessScore)}$glareWarn)"
                } else {
                    "${slot.shortLabel} saved (sharpness ${"%.0f".format(result.sharpnessScore)}, est L/R ${CenteringCalculator.formatSplit(result.estimatedLeftPct)}$glareWarn)"
                }
                withSlot.copy(
                    activeSlot = nextSlot,
                    isBusy = false,
                    gradeEstimate = newGrade,
                    statusMessage = msg,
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
            processBitmapForActiveSlot(bitmap, guideRect = null)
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
            _uiState.update { it.copy(isBusy = true, statusMessage = "Identifying card & inspecting 4 corners...") }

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
            val cornerPaths = state.bestCornerPathsInDisplayOrder.filterNotNull()

            // Send front, back, AND dedicated 4 corner macro photos to backend inspection
            val gradeResult = apiClient.inspectImages(
                baseUrl = baseUrl,
                frontLeftPct = centering.frontLeftPct,
                frontTopPct = centering.frontTopPct,
                backLeftPct = centering.backLeftPct,
                backTopPct = centering.backTopPct,
                hasBackMeasurement = centering.hasBackMeasurement,
                hasRakingLight = defects.hasRakingLight,
                frontImagePath = front?.imagePath,
                backImagePath = back?.imagePath,
                cornerCropPaths = cornerPaths,
            ).getOrElse {
                apiClient.estimateGrade(
                    baseUrl,
                    GradeEstimateRequest(centering, defects),
                ).getOrElse {
                    CenteringCalculator.estimateGradeOffline(centering, defects)
                }
            }

            _uiState.update {
                it.copy(
                    isBusy = false,
                    editingVaultId = 0L,
                    identity = identity,
                    initialPredictedIdentity = identity,
                    betaCropStatus = "CLEAN",
                    betaKnownSlabGrade = "RAW",
                    betaDefectTags = emptySet(),
                    betaVerdictAgreement = "AGREE",
                    identifyWarnings = warnings,
                    centering = centering,
                    defects = defects.copy(
                        cornersScore = gradeResult.cornersScore,
                        edgesScore = gradeResult.edgesScore,
                        surfaceScore = gradeResult.surfaceScore,
                    ),
                    gradeEstimate = gradeResult,
                    statusMessage = null,
                )
            }
            fetchMarketComps()
            onReadyForDetail()
        }
    }

    fun updateIdentity(transform: (CardIdentity) -> CardIdentity) {
        _uiState.update { state ->
            val updatedIdentity = transform(state.identity)
            val refreshedLinks = CenteringCalculator.buildFreeDeepLinks(updatedIdentity)
            val updatedComps = state.marketComps?.copy(
                deepLinks = refreshedLinks,
            )
            state.copy(
                identity = updatedIdentity,
                marketComps = updatedComps,
            )
        }
    }

    /**
     * Pure client-side TCDB URL parser (zero network requests to tcdb.com):
     * extracts pid/sid/cid onto identity and immediately refreshes deep links.
     */
    fun applyPastedTcdbUrl(url: String): Boolean {
        val parsed = TcdbLinkHelper.parseTcdbUrl(url)
        if (parsed == null) {
            _uiState.update {
                it.copy(statusMessage = "Paste a valid tcdb.com card, set, or player URL.")
            }
            return false
        }
        _uiState.update { state ->
            val updatedIdentity = state.identity.copy(
                tcdbPid = parsed.pid ?: state.identity.tcdbPid,
                tcdbSid = parsed.sid ?: state.identity.tcdbSid,
                tcdbCid = parsed.cid ?: state.identity.tcdbCid,
            )
            val refreshedLinks = CenteringCalculator.buildFreeDeepLinks(updatedIdentity)
            val baseQ = CenteringCalculator.buildBaseQuery(updatedIdentity)
            val updatedComps = (state.marketComps ?: MarketCompsResponse(
                queryRaw = "$baseQ -PSA -BGS -SGC",
                queryGraded = "$baseQ PSA 10",
            )).copy(deepLinks = refreshedLinks)
            val linkedParts = listOfNotNull(
                updatedIdentity.tcdbPid?.let { "pid=$it" },
                updatedIdentity.tcdbSid?.let { "sid=$it" },
                updatedIdentity.tcdbCid?.let { "cid=$it" },
            ).joinToString(", ")
            state.copy(
                identity = updatedIdentity,
                marketComps = updatedComps,
                statusMessage = "Linked TCDB ($linkedParts)",
            )
        }
        return true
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
            val comps = result.fold(
                onSuccess = { remote ->
                    val localLinks = CenteringCalculator.buildFreeDeepLinks(state.identity)
                    val mergedLinks = LinkedHashMap(localLinks).apply {
                        putAll(remote.deepLinks)
                        if (
                            state.identity.tcdbPid != null ||
                            state.identity.tcdbSid != null ||
                            state.identity.tcdbCid != null
                        ) {
                            putAll(TcdbLinkHelper.buildTcdbDeepLinks(state.identity))
                        }
                    }
                    remote.copy(deepLinks = mergedLinks)
                },
                onFailure = {
                    val links = CenteringCalculator.buildFreeDeepLinks(state.identity)
                    val baseQ = CenteringCalculator.buildBaseQuery(state.identity)
                    MarketCompsResponse(
                        queryRaw = "$baseQ -PSA -BGS -SGC",
                        queryGraded = "$baseQ PSA 10",
                        deepLinks = links,
                        sourcesUsed = listOf("on_device_deep_links"),
                        warnings = listOf("Backend unreachable — use 130point / eBay Sold links or enter comps manually."),
                    )
                },
            )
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
        val cornerPaths = state.bestCornerPathsInDisplayOrder.filterNotNull()
        viewModelScope.launch {
            _uiState.update { it.copy(isBusy = true, statusMessage = "Inspecting 4 corner macros & surface via backend...") }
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
                cornerCropPaths = cornerPaths,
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
            cornerImagePaths = state.bestCornerPathsInDisplayOrder.filterNotNull(),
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
                initialPredictedIdentity = record.identity,
                betaCropStatus = "CLEAN",
                betaKnownSlabGrade = "RAW",
                betaDefectTags = emptySet(),
                betaVerdictAgreement = "AGREE",
                frontCapture = record.frontImagePath?.let { p -> CaptureSlotResult(p, record.identity.rawOcrText) },
                backCapture = record.backImagePath?.let { p -> CaptureSlotResult(p, "") },
                cornerTlCapture = record.cornerImagePaths.getOrNull(0)?.let { p -> CaptureSlotResult(p, "") },
                cornerTrCapture = record.cornerImagePaths.getOrNull(1)?.let { p -> CaptureSlotResult(p, "") },
                cornerBlCapture = record.cornerImagePaths.getOrNull(2)?.let { p -> CaptureSlotResult(p, "") },
                cornerBrCapture = record.cornerImagePaths.getOrNull(3)?.let { p -> CaptureSlotResult(p, "") },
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
        val settings = _uiState.value.feeSettings
        val url = settings.backendUrl
        viewModelScope.launch {
            val res = apiClient.updateTokens(url, request, adminPin = settings.betaAdminPin)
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

    fun setBetaCropStatus(status: String) {
        _uiState.update { it.copy(betaCropStatus = status) }
    }

    fun setBetaKnownSlabGrade(grade: String) {
        _uiState.update { it.copy(betaKnownSlabGrade = grade) }
    }

    fun toggleBetaDefectTag(tag: String) {
        _uiState.update { state ->
            val updated = state.betaDefectTags.toMutableSet()
            if (!updated.add(tag)) {
                updated.remove(tag)
            }
            state.copy(betaDefectTags = updated)
        }
    }

    fun setBetaVerdictAgreement(agreement: String) {
        _uiState.update { it.copy(betaVerdictAgreement = agreement) }
    }

    fun saveToVaultAndSendBetaSample() {
        saveCurrentToVault()
        val state = _uiState.value
        val feeSettings = state.feeSettings
        val knownGradeRaw = state.betaKnownSlabGrade.trim()
        val isGradedSlab = knownGradeRaw.isNotBlank() && !knownGradeRaw.equals("RAW", ignoreCase = true)
        val parsedGrader = if (!isGradedSlab) {
            null
        } else {
            val upper = knownGradeRaw.uppercase()
            when {
                upper.startsWith("PSA") -> "PSA"
                upper.startsWith("SGC") -> "SGC"
                upper.startsWith("BGS") -> "BGS"
                upper.startsWith("TAG") -> "TAG"
                else -> upper.substringBefore(" ").ifBlank { null }
            }
        }

        val cameraMeta = buildMap<String, String> {
            put("zoom_ratio", "%.2f".format(state.selectedZoomRatio))
            state.frontCapture?.let { f ->
                put("front_sharpness", "%.1f".format(f.sharpnessScore))
                put("front_glare", "%.3f".format(f.glareRatio))
                put("front_perspective_warped", f.perspectiveWarped.toString())
            }
            state.backCapture?.let { b ->
                put("back_sharpness", "%.1f".format(b.sharpnessScore))
                put("back_glare", "%.3f".format(b.glareRatio))
                put("back_perspective_warped", b.perspectiveWarped.toString())
            }
        }

        val manualComps = buildMap<String, Double> {
            state.manualRawPrice.toDoubleOrNull()?.let { put("raw", it) }
            state.manualPsa9Price.toDoubleOrNull()?.let { put("psa9", it) }
            state.manualPsa10Price.toDoubleOrNull()?.let { put("psa10", it) }
        }

        val req = BetaFeedbackRequest(
            scanId = "scan_${System.currentTimeMillis()}",
            testerId = feeSettings.testerId.trim().ifBlank { "jason" },
            deviceModel = "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}".trim(),
            androidVersion = android.os.Build.VERSION.RELEASE ?: "",
            predictedIdentity = state.initialPredictedIdentity,
            finalIdentity = state.identity,
            predictedGrade = state.gradeEstimate.projectedPsaGrade,
            predictedSubgrades = mapOf(
                "centering" to state.gradeEstimate.centeringScore,
                "corners" to state.gradeEstimate.cornersScore,
                "edges" to state.gradeEstimate.edgesScore,
                "surface" to state.gradeEstimate.surfaceScore,
            ),
            knownSlabGrader = parsedGrader,
            knownSlabGrade = if (isGradedSlab) knownGradeRaw else null,
            cropStatus = state.betaCropStatus,
            defectTags = state.betaDefectTags.toList(),
            cameraMeta = cameraMeta,
            manualComps = manualComps,
            predictedVerdict = state.roiResponse?.verdict ?: "INSUFFICIENT_COMPS",
            verdictAgreement = state.betaVerdictAgreement,
            notes = state.cardNotes,
        )

        val baseUrl = feeSettings.backendUrl
        val cornerPaths = state.bestCornerPathsInDisplayOrder.filterNotNull()

        viewModelScope.launch {
            _uiState.update { it.copy(isBusy = true, statusMessage = "Sending beta telemetry sample...") }
            val result = if (feeSettings.uploadBetaPhotos) {
                apiClient.submitBetaFeedbackWithPhotos(
                    baseUrl = baseUrl,
                    payload = req,
                    frontImagePath = state.frontCapture?.imagePath,
                    backImagePath = state.backCapture?.imagePath,
                    cornerCropPaths = cornerPaths,
                )
            } else {
                apiClient.submitBetaFeedback(baseUrl = baseUrl, payload = req)
            }

            result.fold(
                onSuccess = { resp ->
                    flushQueuedBetaSamplesInternal(baseUrl)
                    _uiState.update {
                        it.copy(
                            isBusy = false,
                            queuedBetaCount = vaultRepo.getQueuedBetaCount(),
                            statusMessage = "Saved to Vault & Beta Sample #${resp.totalSamples} sent (${resp.identityDiffFields.size} ID diffs logged)",
                        )
                    }
                },
                onFailure = {
                    vaultRepo.enqueueBetaFeedback(req)
                    val pending = vaultRepo.getQueuedBetaCount()
                    _uiState.update {
                        it.copy(
                            isBusy = false,
                            queuedBetaCount = pending,
                            statusMessage = "Saved to Vault • Offline: Beta sample queued ($pending pending)",
                        )
                    }
                },
            )
        }
    }

    private suspend fun flushQueuedBetaSamplesInternal(baseUrl: String): Pair<Int, Int> {
        val queued = vaultRepo.getQueuedBetaFeedback()
        var sent = 0
        var failed = 0
        for ((rowId, payload) in queued) {
            val res = apiClient.submitBetaFeedback(baseUrl = baseUrl, payload = payload)
            if (res.isSuccess) {
                vaultRepo.deleteQueuedBetaFeedback(rowId)
                sent++
            } else {
                failed++
                break
            }
        }
        return sent to failed
    }

    fun syncQueuedBetaSamples() {
        val baseUrl = _uiState.value.feeSettings.backendUrl
        viewModelScope.launch {
            val beforeCount = vaultRepo.getQueuedBetaCount()
            if (beforeCount == 0) {
                _uiState.update {
                    it.copy(
                        queuedBetaCount = 0,
                        backendConnectionStatus = "No queued beta samples to sync",
                        statusMessage = "No queued beta samples to sync",
                    )
                }
                return@launch
            }
            _uiState.update {
                it.copy(
                    isBusy = true,
                    backendConnectionStatus = "Syncing $beforeCount queued beta sample(s)...",
                )
            }
            val (sent, failed) = flushQueuedBetaSamplesInternal(baseUrl)
            val remaining = vaultRepo.getQueuedBetaCount()
            val msg = if (failed == 0) {
                "Synced $sent queued beta sample(s)"
            } else {
                "Synced $sent beta sample(s); $remaining still queued (backend unreachable)"
            }
            _uiState.update {
                it.copy(
                    isBusy = false,
                    queuedBetaCount = remaining,
                    backendConnectionStatus = msg,
                    statusMessage = msg,
                )
            }
        }
    }
}
