package com.cardscrape.app.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
enum class Sport(val displayName: String) {
    BASEBALL("MLB Baseball"),
    BASKETBALL("NBA Basketball"),
    FOOTBALL("NFL Football"),
    HOCKEY("NHL Hockey"),
    UNKNOWN("Big-4 Sports"),
}

@Serializable
data class CardIdentity(
    @SerialName("player_name") val playerName: String = "",
    val sport: Sport = Sport.UNKNOWN,
    val team: String = "",
    val year: Int? = null,
    val maker: String = "",
    @SerialName("set_name") val setName: String = "",
    val subset: String = "",
    @SerialName("card_number") val cardNumber: String = "",
    val parallel: String = "Base",
    @SerialName("parallel_candidates") val parallelCandidates: List<String> = listOf("Base"),
    @SerialName("serial_numbered") val serialNumbered: String? = null,
    @SerialName("is_rookie") val isRookie: Boolean = false,
    @SerialName("is_auto") val isAuto: Boolean = false,
    @SerialName("is_relic") val isRelic: Boolean = false,
    @SerialName("slab_grader") val slabGrader: String? = null,
    @SerialName("slab_cert") val slabCert: String? = null,
    @SerialName("tcdb_pid") val tcdbPid: Int? = null,
    @SerialName("tcdb_sid") val tcdbSid: Int? = null,
    @SerialName("tcdb_cid") val tcdbCid: Int? = null,
    @SerialName("psa_spec_id") val psaSpecId: Int? = null,
    @SerialName("psa_gem_rate") val psaGemRate: Double? = null,
    @SerialName("psa_total_pop") val psaTotalPop: Int? = null,
    val confidence: Double = 0.0,
    @SerialName("source_provider") val sourceProvider: String = "on_device_ocr",
    @SerialName("raw_ocr_text") val rawOcrText: String = "",
)

@Serializable
data class IdentifyResponse(
    val identity: CardIdentity,
    val warnings: List<String> = emptyList(),
)

@Serializable
data class CenteringInput(
    @SerialName("front_left_pct") val frontLeftPct: Double = 50.0,
    @SerialName("front_top_pct") val frontTopPct: Double = 50.0,
    @SerialName("back_left_pct") val backLeftPct: Double = 50.0,
    @SerialName("back_top_pct") val backTopPct: Double = 50.0,
    @SerialName("has_back_measurement") val hasBackMeasurement: Boolean = false,
)

@Serializable
data class DefectInputs(
    @SerialName("corners_score") val cornersScore: Double = 9.0,
    @SerialName("edges_score") val edgesScore: Double = 9.0,
    @SerialName("surface_score") val surfaceScore: Double = 9.0,
    @SerialName("has_raking_light") val hasRakingLight: Boolean = false,
    @SerialName("detected_issues") val detectedIssues: List<String> = emptyList(),
)

@Serializable
data class GradeEstimateRequest(
    val centering: CenteringInput = CenteringInput(),
    val defects: DefectInputs = DefectInputs(),
)

@Serializable
data class CenteringSummary(
    @SerialName("front_lr") val frontLr: String,
    @SerialName("front_tb") val frontTb: String,
    @SerialName("front_worst_major_pct") val frontWorstMajorPct: Double,
    @SerialName("back_lr") val backLr: String,
    @SerialName("back_tb") val backTb: String,
    @SerialName("back_worst_major_pct") val backWorstMajorPct: Double,
    val ceilings: Map<String, String> = emptyMap(),
)

@Serializable
data class GradeEstimateResponse(
    @SerialName("centering_summary") val centeringSummary: CenteringSummary,
    @SerialName("centering_score") val centeringScore: Double,
    @SerialName("corners_score") val cornersScore: Double,
    @SerialName("edges_score") val edgesScore: Double,
    @SerialName("surface_score") val surfaceScore: Double,
    @SerialName("projected_psa_grade") val projectedPsaGrade: Int,
    @SerialName("projected_label") val projectedLabel: String,
    @SerialName("grade_probabilities") val gradeProbabilities: Map<String, Double>,
    val confidence: String,
    val notes: List<String> = emptyList(),
)

@Serializable
data class MarketCompsRequest(
    val identity: CardIdentity,
    @SerialName("include_active") val includeActive: Boolean = true,
    @SerialName("include_sold") val includeSold: Boolean = true,
)

@Serializable
data class MarketListing(
    val title: String,
    @SerialName("price_usd") val priceUsd: Double,
    @SerialName("shipping_usd") val shippingUsd: Double = 0.0,
    @SerialName("total_usd") val totalUsd: Double,
    @SerialName("condition_bucket") val conditionBucket: String,
    @SerialName("listing_type") val listingType: String,
    val source: String,
    @SerialName("sold_date") val soldDate: String? = null,
    val url: String? = null,
)

@Serializable
data class MarketSummaryStats(
    @SerialName("raw_sold_median") val rawSoldMedian: Double? = null,
    @SerialName("raw_sold_count") val rawSoldCount: Int = 0,
    @SerialName("raw_active_floor") val rawActiveFloor: Double? = null,
    @SerialName("graded_sold_medians") val gradedSoldMedians: Map<String, Double> = emptyMap(),
    @SerialName("graded_sold_counts") val gradedSoldCounts: Map<String, Int> = emptyMap(),
    @SerialName("graded_active_floors") val gradedActiveFloors: Map<String, Double> = emptyMap(),
)

@Serializable
data class MarketCompsResponse(
    @SerialName("query_raw") val queryRaw: String,
    @SerialName("query_graded") val queryGraded: String,
    val stats: MarketSummaryStats = MarketSummaryStats(),
    @SerialName("recent_sales") val recentSales: List<MarketListing> = emptyList(),
    @SerialName("active_listings") val activeListings: List<MarketListing> = emptyList(),
    @SerialName("deep_links") val deepLinks: Map<String, String> = emptyMap(),
    @SerialName("sources_used") val sourcesUsed: List<String> = emptyList(),
    val warnings: List<String> = emptyList(),
)

@Serializable
data class GraderTierFee(
    val grader: String,
    @SerialName("tier_name") val tierName: String,
    @SerialName("fee_usd") val feeUsd: Double,
    @SerialName("max_declared_value_usd") val maxDeclaredValueUsd: Double? = null,
)

@Serializable
data class RoiRequest(
    @SerialName("grade_probabilities") val gradeProbabilities: Map<String, Double>,
    @SerialName("raw_value_usd") val rawValueUsd: Double? = null,
    @SerialName("graded_values_usd") val gradedValuesUsd: Map<String, Double> = emptyMap(),
    @SerialName("selling_fee_pct") val sellingFeePct: Double = 0.1325,
    @SerialName("personal_collection_hold") val personalCollectionHold: Boolean = false,
    @SerialName("shipping_total_usd") val shippingTotalUsd: Double = 22.0,
    @SerialName("batch_size") val batchSize: Int = 1,
    @SerialName("custom_fees") val customFees: List<GraderTierFee>? = null,
)

@Serializable
data class GraderRoiBreakdown(
    val grader: String,
    @SerialName("tier_name") val tierName: String,
    @SerialName("grading_fee_usd") val gradingFeeUsd: Double,
    @SerialName("amortized_shipping_usd") val amortizedShippingUsd: Double,
    @SerialName("expected_graded_gross_usd") val expectedGradedGrossUsd: Double,
    @SerialName("net_if_graded_usd") val netIfGradedUsd: Double,
    @SerialName("net_if_raw_usd") val netIfRawUsd: Double,
    @SerialName("grading_advantage_usd") val gradingAdvantageUsd: Double,
    @SerialName("roi_on_cost_pct") val roiOnCostPct: Double,
    @SerialName("break_even_graded_value_usd") val breakEvenGradedValueUsd: Double,
)

@Serializable
data class RoiResponse(
    val verdict: String,
    val headline: String,
    @SerialName("recommended_grader") val recommendedGrader: String? = null,
    @SerialName("recommended_tier") val recommendedTier: String? = null,
    @SerialName("best_grading_advantage_usd") val bestGradingAdvantageUsd: Double? = null,
    @SerialName("net_raw_usd") val netRawUsd: Double? = null,
    val breakdowns: List<GraderRoiBreakdown> = emptyList(),
    val rationale: List<String> = emptyList(),
)

@Serializable
data class TokenUpdateRequest(
    @SerialName("gemini_api_key") val geminiApiKey: String? = null,
    @SerialName("gemini_model") val geminiModel: String? = null,
    @SerialName("cardsight_api_key") val cardsightApiKey: String? = null,
    @SerialName("ximilar_api_key") val ximilarApiKey: String? = null,
    @SerialName("sportscardspro_api_token") val sportscardsproApiToken: String? = null,
    @SerialName("ebay_client_id") val ebayClientId: String? = null,
    @SerialName("ebay_client_secret") val ebayClientSecret: String? = null,
    @SerialName("psa_api_token") val psaApiToken: String? = null,
    @SerialName("local_vlm_base_url") val localVlmBaseUrl: String? = null,
    @SerialName("local_vlm_model") val localVlmModel: String? = null,
)

@Serializable
data class ProviderStatus(
    val id: String,
    val label: String,
    val category: String,
    val status: String,
    @SerialName("cost_tier") val costTier: String,
    @SerialName("masked_preview") val maskedPreview: String? = null,
    val notes: String = "",
)

data class UserFeeSettings(
    val backendUrl: String = "http://127.0.0.1:8088",
    val psaValueFee: Double = 39.99,
    val sgcStandardFee: Double = 50.0,
    val cgcEconomyFee: Double = 20.0,
    val bgsStandardFee: Double = 35.0,
    val tagStandardFee: Double = 29.95,
    val shippingTotal: Double = 22.0,
    val batchSize: Int = 1,
    val sellingFeePct: Double = 0.1325,
    val personalCollectionHold: Boolean = false,
    val testerId: String = "jason",
    val betaTesterMode: Boolean = true,
    val uploadBetaPhotos: Boolean = false,
    val betaAdminPin: String = "",
)

@Serializable
data class BetaFeedbackRequest(
    @SerialName("scan_id") val scanId: String,
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("tester_id") val testerId: String = "jason",
    @SerialName("device_model") val deviceModel: String = "",
    @SerialName("android_version") val androidVersion: String = "",
    @SerialName("app_version") val appVersion: String = "0.1.0",
    @SerialName("predicted_identity") val predictedIdentity: CardIdentity = CardIdentity(),
    @SerialName("final_identity") val finalIdentity: CardIdentity = CardIdentity(),
    @SerialName("predicted_grade") val predictedGrade: Int = 9,
    @SerialName("predicted_subgrades") val predictedSubgrades: Map<String, Double> = emptyMap(),
    @SerialName("known_slab_grader") val knownSlabGrader: String? = null,
    @SerialName("known_slab_grade") val knownSlabGrade: String? = null,
    @SerialName("known_subgrades") val knownSubgrades: Map<String, Double> = emptyMap(),
    @SerialName("crop_status") val cropStatus: String = "CLEAN",
    @SerialName("defect_tags") val defectTags: List<String> = emptyList(),
    @SerialName("camera_meta") val cameraMeta: Map<String, String> = emptyMap(),
    @SerialName("manual_comps") val manualComps: Map<String, Double> = emptyMap(),
    @SerialName("predicted_verdict") val predictedVerdict: String = "INSUFFICIENT_COMPS",
    @SerialName("verdict_agreement") val verdictAgreement: String = "AGREE",
    val notes: String = "",
)

@Serializable
data class BetaFeedbackResponse(
    val status: String = "recorded",
    @SerialName("scan_id") val scanId: String = "",
    @SerialName("identity_diff_fields") val identityDiffFields: List<String> = emptyList(),
    @SerialName("total_samples") val totalSamples: Int = 0,
)

data class CaptureSlotResult(
    val imagePath: String,
    val ocrText: String,
    val detectedCert: String? = null,
    val sharpnessScore: Double = 0.0,
    val glareRatio: Double = 0.0,
    val perspectiveWarped: Boolean = false,
    val cornerCropPaths: List<String> = emptyList(),
    val estimatedLeftPct: Double = 50.0,
    val estimatedTopPct: Double = 50.0,
)

data class VaultCardRecord(
    val id: Long = 0L,
    val createdAtEpochMs: Long = System.currentTimeMillis(),
    val identity: CardIdentity,
    val frontImagePath: String? = null,
    val backImagePath: String? = null,
    val rakingImagePath: String? = null,
    val cornerImagePaths: List<String> = emptyList(),
    val centering: CenteringInput = CenteringInput(),
    val defects: DefectInputs = DefectInputs(),
    val projectedPsaGrade: Int = 9,
    val rawValueUsd: Double? = null,
    val psa9ValueUsd: Double? = null,
    val psa10ValueUsd: Double? = null,
    val verdict: String = "INSUFFICIENT_COMPS",
    val gradingAdvantageUsd: Double? = null,
    val notes: String = "",
)
