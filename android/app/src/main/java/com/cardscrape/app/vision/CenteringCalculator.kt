package com.cardscrape.app.vision

import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.CenteringSummary
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.GradeEstimateResponse
import com.cardscrape.app.data.model.GraderRoiBreakdown
import com.cardscrape.app.data.model.GraderTierFee
import com.cardscrape.app.data.model.RoiResponse
import com.cardscrape.app.data.model.Sport
import java.net.URLEncoder
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.round

object CenteringCalculator {

    private val psaLabels = mapOf(
        10 to "PSA 10 (Gem Mint)",
        9 to "PSA 9 (Mint)",
        8 to "PSA 8 (NM-MT)",
        7 to "PSA 7 (NM)",
        6 to "PSA 6 (EX-MT)",
        5 to "PSA 5 or Lower",
    )

    fun majorPct(sidePct: Double): Double {
        val clamped = sidePct.coerceIn(5.0, 95.0)
        return round(max(clamped, 100.0 - clamped) * 10.0) / 10.0
    }

    fun formatSplit(sidePct: Double): String {
        val clamped = sidePct.coerceIn(5.0, 95.0)
        val other = 100.0 - clamped
        val major = round(max(clamped, other) * 10.0) / 10.0
        val minor = round((100.0 - major) * 10.0) / 10.0
        return if (major % 1.0 == 0.0 && minor % 1.0 == 0.0) {
            "${major.toInt()}/${minor.toInt()}"
        } else {
            "%.1f/%.1f".format(major, minor)
        }
    }

    fun psaCenteringCeiling(frontWorst: Double, backWorst: Double, hasBack: Boolean = true): Int {
        val effectiveBack = if (hasBack) backWorst else 50.0
        return when {
            frontWorst <= 55.0 && effectiveBack <= 75.0 -> 10
            frontWorst <= 60.0 && effectiveBack <= 90.0 -> 9
            frontWorst <= 65.0 && effectiveBack <= 90.0 -> 8
            frontWorst <= 70.0 -> 7
            frontWorst <= 75.0 -> 6
            else -> 5
        }
    }

    fun bgsCenteringCeiling(frontWorst: Double, backWorst: Double, hasBack: Boolean = true): String {
        val effectiveBack = if (hasBack) backWorst else 50.0
        return when {
            frontWorst <= 50.5 && effectiveBack <= 50.5 -> "BGS 10 (Black Label)"
            frontWorst <= 60.0 && effectiveBack <= 65.0 -> "BGS 9.5 (Gem Mint)"
            frontWorst <= 65.0 && effectiveBack <= 70.0 -> "BGS 9.0 (Mint)"
            frontWorst <= 70.0 -> "BGS 8.5 (NM-MT+)"
            frontWorst <= 75.0 -> "BGS 8.0 (NM-MT)"
            else -> "BGS <=7.5"
        }
    }

    fun cgcCenteringCeiling(frontWorst: Double, backWorst: Double, hasBack: Boolean = true): String {
        val effectiveBack = if (hasBack) backWorst else 50.0
        return when {
            frontWorst <= 55.0 && effectiveBack <= 75.0 -> "CGC 10 (Pristine)"
            frontWorst <= 60.0 && effectiveBack <= 75.0 -> "CGC 10 (Gem Mint)"
            frontWorst <= 62.0 && effectiveBack <= 80.0 -> "CGC 9.5 (Mint+)"
            frontWorst <= 65.0 -> "CGC 9.0 (Mint)"
            frontWorst <= 70.0 -> "CGC 8.5 (NM-MT+)"
            else -> "CGC <=8.0"
        }
    }

    fun sgcCenteringCeiling(frontWorst: Double, backWorst: Double, hasBack: Boolean = true): String {
        val effectiveBack = if (hasBack) backWorst else 50.0
        return when {
            frontWorst <= 52.0 && effectiveBack <= 70.0 -> "SGC 10 (Pristine)"
            frontWorst <= 55.0 && effectiveBack <= 75.0 -> "SGC 10 (Gem Mint)"
            frontWorst <= 60.0 && effectiveBack <= 80.0 -> "SGC 9.5 (Mint+)"
            frontWorst <= 65.0 -> "SGC 9.0 (Mint)"
            frontWorst <= 70.0 -> "SGC 8.5 (NM-MT+)"
            else -> "SGC <=8.0"
        }
    }

    fun estimateGradeOffline(
        centering: CenteringInput,
        defects: DefectInputs,
    ): GradeEstimateResponse {
        val frontLrMajor = majorPct(centering.frontLeftPct)
        val frontTbMajor = majorPct(centering.frontTopPct)
        val frontWorst = max(frontLrMajor, frontTbMajor)

        val backLrMajor = majorPct(centering.backLeftPct)
        val backTbMajor = majorPct(centering.backTopPct)
        val backWorst = max(backLrMajor, backTbMajor)

        val psaCap = psaCenteringCeiling(frontWorst, backWorst, centering.hasBackMeasurement)
        val centeringScore = when (psaCap) {
            10 -> if (frontWorst <= 51.5) 10.0 else 9.5
            9 -> 9.0
            8 -> 8.0
            7 -> 7.0
            6 -> 6.0
            else -> 5.0
        }

        val minPhysical = min(defects.cornersScore, min(defects.edgesScore, defects.surfaceScore))
        val weighted = 0.20 * centeringScore +
            0.30 * defects.cornersScore +
            0.25 * defects.edgesScore +
            0.25 * defects.surfaceScore
        val effective = min(weighted, minPhysical + 0.5)

        var (p10, p9, p8, p7) = when {
            effective >= 9.6 -> listOf(0.72, 0.23, 0.04, 0.01)
            effective >= 9.25 -> listOf(0.48, 0.40, 0.10, 0.02)
            effective >= 8.75 -> listOf(0.18, 0.57, 0.20, 0.05)
            effective >= 8.2 -> listOf(0.04, 0.40, 0.44, 0.12)
            effective >= 7.5 -> listOf(0.0, 0.14, 0.56, 0.30)
            else -> listOf(0.0, 0.03, 0.22, 0.75)
        }

        if (psaCap <= 9) {
            val disc10 = if (centeringScore >= 9.0) p10 * 0.15 else 0.0
            p9 += p10 - disc10
            p10 = disc10
        }
        if (psaCap <= 8) {
            p8 += p9 * 0.75
            p9 *= 0.25
            p10 = 0.0
        }
        if (psaCap <= 7) {
            p7 += p8 * 0.75 + p9
            p8 *= 0.25
            p9 = 0.0
            p10 = 0.0
        }
        if (!defects.hasRakingLight && p10 > 0.0) {
            val shift = p10 * 0.15
            p10 -= shift
            p9 += shift
        }

        val total = (p10 + p9 + p8 + p7).takeIf { it > 0.0 } ?: 1.0
        val rawMap = mutableMapOf(
            "PSA_10" to round((p10 / total) * 10000.0) / 10000.0,
            "PSA_9" to round((p9 / total) * 10000.0) / 10000.0,
            "PSA_8" to round((p8 / total) * 10000.0) / 10000.0,
            "PSA_7_OR_LESS" to round((p7 / total) * 10000.0) / 10000.0,
        )
        val drift = round((1.0 - rawMap.values.sum()) * 10000.0) / 10000.0
        if (drift != 0.0) {
            val topKey = rawMap.maxBy { it.value }.key
            rawMap[topKey] = round((rawMap.getValue(topKey) + drift) * 10000.0) / 10000.0
        }

        val keyToGrade = mapOf("PSA_10" to 10, "PSA_9" to 9, "PSA_8" to 8, "PSA_7_OR_LESS" to 7)
        val topKey = rawMap.maxBy { it.value }.key
        var projectedGrade = keyToGrade.getValue(topKey)
        if (projectedGrade == 7 && psaCap < 7) projectedGrade = psaCap

        val notes = mutableListOf<String>()
        if (frontWorst > 55.0) {
            notes += "Front worst centering (${formatSplit(centering.frontLeftPct)} L/R, ${formatSplit(centering.frontTopPct)} T/B) exceeds PSA 10 55/45 rule."
        }
        if (!centering.hasBackMeasurement) {
            notes += "Back image unmeasured; back centering assumed within 75/25."
        }
        if (!defects.hasRakingLight) {
            notes += "Flat lighting only: add a 15 deg raking-light shot to surface hairline scratches."
        }
        notes += defects.detectedIssues

        val confidence = when {
            centering.hasBackMeasurement && defects.hasRakingLight -> "HIGH"
            centering.hasBackMeasurement || defects.hasRakingLight -> "MEDIUM"
            else -> "LOW"
        }

        val summary = CenteringSummary(
            frontLr = formatSplit(centering.frontLeftPct),
            frontTb = formatSplit(centering.frontTopPct),
            frontWorstMajorPct = frontWorst,
            backLr = if (centering.hasBackMeasurement) formatSplit(centering.backLeftPct) else "Unmeasured",
            backTb = if (centering.hasBackMeasurement) formatSplit(centering.backTopPct) else "Unmeasured",
            backWorstMajorPct = if (centering.hasBackMeasurement) backWorst else 50.0,
            ceilings = mapOf(
                "PSA" to (psaLabels[psaCap] ?: "PSA $psaCap"),
                "BGS" to bgsCenteringCeiling(frontWorst, backWorst, centering.hasBackMeasurement),
                "CGC" to cgcCenteringCeiling(frontWorst, backWorst, centering.hasBackMeasurement),
                "SGC" to sgcCenteringCeiling(frontWorst, backWorst, centering.hasBackMeasurement),
            ),
        )

        return GradeEstimateResponse(
            centeringSummary = summary,
            centeringScore = centeringScore,
            cornersScore = defects.cornersScore,
            edgesScore = defects.edgesScore,
            surfaceScore = defects.surfaceScore,
            projectedPsaGrade = projectedGrade,
            projectedLabel = psaLabels[projectedGrade] ?: "PSA $projectedGrade",
            gradeProbabilities = rawMap,
            confidence = confidence,
            notes = notes,
        )
    }

    fun evaluateRoiOffline(
        probabilities: Map<String, Double>,
        rawValueUsd: Double?,
        gradedValuesUsd: Map<String, Double>,
        sellingFeePct: Double,
        personalCollectionHold: Boolean,
        shippingTotalUsd: Double,
        batchSize: Int,
        fees: List<GraderTierFee>,
    ): RoiResponse {
        val v10 = gradedValuesUsd["PSA_10"]
        val v9 = gradedValuesUsd["PSA_9"]
        val hasAnyGraded = (v10 ?: 0.0) > 0.0 || (v9 ?: 0.0) > 0.0
        if (rawValueUsd == null || !hasAnyGraded) {
            return RoiResponse(
                verdict = "INSUFFICIENT_COMPS",
                headline = "Add Raw + at least one Graded sold comp to evaluate grading ROI.",
                rationale = listOf("Use 130point / eBay Sold buttons or enter sold comps manually below."),
            )
        }
        val estV9 = v9 ?: max(rawValueUsd * 1.05, (v10 ?: 0.0) * 0.42)
        val estV10 = v10 ?: (estV9 * 2.2)
        val estV8 = gradedValuesUsd["PSA_8"] ?: (rawValueUsd * 0.85)
        val estV7 = gradedValuesUsd["PSA_7_OR_LESS"] ?: (rawValueUsd * 0.55)

        val p10 = probabilities["PSA_10"] ?: 0.2
        val p9 = probabilities["PSA_9"] ?: 0.55
        val p8 = probabilities["PSA_8"] ?: 0.2
        val p7 = probabilities["PSA_7_OR_LESS"] ?: 0.05
        val expectedGross = p10 * estV10 + p9 * estV9 + p8 * estV8 + p7 * estV7

        val feeRate = if (personalCollectionHold) 0.0 else sellingFeePct
        val netRaw = round(rawValueUsd * (1.0 - feeRate) * 100.0) / 100.0
        val shipPerCard = round((shippingTotalUsd / max(1, batchSize)) * 100.0) / 100.0

        val breakdowns = fees.map { tier ->
            val liq = when (tier.grader) {
                "PSA" -> 1.0
                "BGS" -> 0.94
                "SGC" -> 0.90
                else -> 0.85
            }
            val adjGross = round(expectedGross * liq * 100.0) / 100.0
            val cost = tier.feeUsd + shipPerCard
            val netGraded = round((adjGross * (1.0 - feeRate) - cost) * 100.0) / 100.0
            val adv = round((netGraded - netRaw) * 100.0) / 100.0
            val roiPct = if (cost > 0) round((adv / cost) * 1000.0) / 10.0 else 0.0
            val breakEven = round((rawValueUsd + cost / max(0.01, 1.0 - feeRate)) * 100.0) / 100.0
            GraderRoiBreakdown(
                grader = tier.grader,
                tierName = tier.tierName,
                gradingFeeUsd = tier.feeUsd,
                amortizedShippingUsd = shipPerCard,
                expectedGradedGrossUsd = adjGross,
                netIfGradedUsd = netGraded,
                netIfRawUsd = netRaw,
                gradingAdvantageUsd = adv,
                roiOnCostPct = roiPct,
                breakEvenGradedValueUsd = breakEven,
            )
        }.sortedByDescending { it.gradingAdvantageUsd }

        val best = breakdowns.first()
        val net10 = estV10 * (1.0 - feeRate) - (best.gradingFeeUsd + shipPerCard)
        val net9 = estV9 * (1.0 - feeRate) - (best.gradingFeeUsd + shipPerCard)

        val (verdict, headline) = when {
            best.gradingAdvantageUsd >= 15.0 && net9 >= netRaw - 5.0 ->
                "GRADE_IT" to "Worth Grading (${best.grader} ${best.tierName}): ${"%+.2f".format(best.gradingAdvantageUsd)} EV"
            best.gradingAdvantageUsd > -5.0 && net10 > netRaw + 20.0 && net9 < netRaw ->
                "BORDERLINE_GEM_OR_BUST" to "Gem-or-Bust: +EV at 10, loses $${"%.2f".format(abs(netRaw - net9))} at 9"
            best.gradingAdvantageUsd >= 5.0 ->
                "GRADE_IT" to "Modest +EV to Grade (${best.grader} ${best.tierName}): ${"%+.2f".format(best.gradingAdvantageUsd)}"
            else ->
                "KEEP_RAW" to "Keep Raw: Grading costs reduce EV by $${"%.2f".format(abs(best.gradingAdvantageUsd))}"
        }

        return RoiResponse(
            verdict = verdict,
            headline = headline,
            recommendedGrader = best.grader,
            recommendedTier = best.tierName,
            bestGradingAdvantageUsd = best.gradingAdvantageUsd,
            netRawUsd = netRaw,
            breakdowns = breakdowns,
            rationale = listOf(
                "Offline EV calc: Raw net $${"%.2f".format(netRaw)} vs ${best.grader} ${best.tierName} net $${"%.2f".format(best.netIfGradedUsd)}",
                "Expected gross $${"%.2f".format(best.expectedGradedGrossUsd)} (PSA 10 $${"%.0f".format(estV10)}, PSA 9 $${"%.0f".format(estV9)}).",
            ),
        )
    }

    fun buildBaseQuery(identity: CardIdentity): String {
        val parts = buildList {
            identity.year?.let { add(it.toString()) }
            if (identity.maker.isNotBlank()) add(identity.maker.trim())
            if (identity.setName.isNotBlank()) add(identity.setName.trim())
            if (identity.playerName.isNotBlank()) add(identity.playerName.trim())
            if (identity.cardNumber.isNotBlank()) add("#${identity.cardNumber.trim().trimStart('#')}")
            if (identity.parallel.isNotBlank() && !identity.parallel.equals("Base", ignoreCase = true)) {
                add(identity.parallel.trim())
            }
        }
        return parts.joinToString(" ").ifBlank { "sports card" }
    }

    fun buildFreeDeepLinks(identity: CardIdentity): Map<String, String> {
        val base = buildBaseQuery(identity)
        val encBase = URLEncoder.encode(base, "UTF-8")
        val encRaw = URLEncoder.encode("$base -PSA -BGS -SGC -CGC -lot -reprint", "UTF-8")
        val encPsa10 = URLEncoder.encode("$base PSA 10 -lot -reprint", "UTF-8")
        val encPsa9 = URLEncoder.encode("$base PSA 9 -lot -reprint", "UTF-8")
        return mapOf(
            "130point_all" to "https://130point.com/sales/?search=$encBase",
            "ebay_sold_raw" to "https://www.ebay.com/sch/i.html?_nkw=$encRaw&LH_Sold=1&LH_Complete=1&_sop=13",
            "ebay_sold_psa10" to "https://www.ebay.com/sch/i.html?_nkw=$encPsa10&LH_Sold=1&LH_Complete=1&_sop=13",
            "ebay_sold_psa9" to "https://www.ebay.com/sch/i.html?_nkw=$encPsa9&LH_Sold=1&LH_Complete=1&_sop=13",
        )
    }

    fun parseOcrOffline(ocrText: String, slabCert: String? = null): CardIdentity {
        val joined = ocrText.lines().map { it.trim() }.filter { it.isNotEmpty() }.joinToString(" ")
        val yearMatch = Regex("""(?:©|copyright|\(c\))?\s*(19[4-9]\d|20[0-2]\d)\b""", RegexOption.IGNORE_CASE).find(joined)
        val year = yearMatch?.groupValues?.getOrNull(1)?.toIntOrNull()

        val makers = listOf("Topps", "Bowman", "Panini", "Upper Deck", "Fleer", "Donruss", "Score", "O-Pee-Chee", "Leaf")
        val maker = makers.firstOrNull { joined.contains(it, ignoreCase = true) } ?: ""

        val sets = listOf("Prizm", "Optic", "Topps Chrome", "Bowman Chrome", "Select", "Mosaic", "Young Guns", "Heritage", "Stadium Club")
        val setName = sets.firstOrNull { joined.contains(it, ignoreCase = true) } ?: ""

        val numMatch = Regex("""(?:#|no\.?\s*)([A-Z]{0,4}-?\d{1,4}[A-Z]?)\b""", RegexOption.IGNORE_CASE).find(joined)
        val cardNum = numMatch?.groupValues?.getOrNull(1)?.uppercase() ?: ""

        val serial = Regex("""\b(\d{1,4}\s*/\s*\d{1,4})\b""").find(joined)?.groupValues?.getOrNull(1)?.replace(" ", "")
        val isRookie = Regex("""\b(rc|rookie|young\s+guns|rated\s+rookie)\b""", RegexOption.IGNORE_CASE).containsMatchIn(joined)

        val sport = when {
            listOf("mlb", "baseball", "pitcher", "yankees", "dodgers").any { joined.contains(it, true) } -> Sport.BASEBALL
            listOf("nba", "basketball", "guard", "lakers", "celtics").any { joined.contains(it, true) } -> Sport.BASKETBALL
            listOf("nfl", "football", "quarterback", "chiefs", "cowboys").any { joined.contains(it, true) } -> Sport.FOOTBALL
            listOf("nhl", "hockey", "young guns", "oilers", "maple leafs").any { joined.contains(it, true) } -> Sport.HOCKEY
            else -> Sport.UNKNOWN
        }

        return CardIdentity(
            playerName = "",
            sport = sport,
            year = year,
            maker = maker,
            setName = setName,
            cardNumber = cardNum,
            parallel = "Base",
            parallelCandidates = listOf("Base", "Silver Prizm", "Refractor", "Holo", "Numbered Parallel"),
            serialNumbered = serial,
            isRookie = isRookie,
            slabCert = slabCert,
            confidence = 0.4,
            sourceProvider = "on_device_ocr",
            rawOcrText = ocrText.trim(),
        )
    }
}
