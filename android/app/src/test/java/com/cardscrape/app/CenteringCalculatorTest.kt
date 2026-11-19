package com.cardscrape.app

import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.GraderTierFee
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.data.model.UserFeeSettings
import com.cardscrape.app.vision.CenteringCalculator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CenteringCalculatorTest {

    @Test
    fun psaCenteringBoundariesMatchStandards() {
        assertEquals(10, CenteringCalculator.psaCenteringCeiling(55.0, 75.0, hasBack = true))
        assertEquals(9, CenteringCalculator.psaCenteringCeiling(56.0, 50.0, hasBack = true))
        assertEquals(9, CenteringCalculator.psaCenteringCeiling(50.0, 80.0, hasBack = true))
        assertEquals(8, CenteringCalculator.psaCenteringCeiling(65.0, 70.0, hasBack = true))
    }

    @Test
    fun sgcBgsCgcAndTagCeilingsMatch2026Standards() {
        // SGC 10 GM requires <= 55/45 BOTH front AND back
        assertEquals("SGC 10 (Pristine)", CenteringCalculator.sgcCenteringCeiling(50.0, 50.0, hasBack = true))
        assertEquals("SGC 10 (Gem Mint)", CenteringCalculator.sgcCenteringCeiling(55.0, 55.0, hasBack = true))
        assertFalse(CenteringCalculator.sgcCenteringCeiling(55.0, 75.0, hasBack = true).contains("10"))

        // BGS 9.5 requires <= 55/45 front & <= 60/40 back
        assertEquals("BGS 10 (Black Label)", CenteringCalculator.bgsCenteringCeiling(50.0, 55.0, hasBack = true))
        assertEquals("BGS 9.5 (Gem Mint)", CenteringCalculator.bgsCenteringCeiling(55.0, 60.0, hasBack = true))
        assertEquals("BGS 9.0 (Mint)", CenteringCalculator.bgsCenteringCeiling(58.0, 60.0, hasBack = true))

        // CGC 10 GM requires <= 55/45 front (50/50 for Pristine)
        assertEquals("CGC 10 (Pristine)", CenteringCalculator.cgcCenteringCeiling(50.0, 55.0, hasBack = true))
        assertEquals("CGC 10 (Gem Mint)", CenteringCalculator.cgcCenteringCeiling(55.0, 75.0, hasBack = true))
        assertEquals("CGC 9.5 (Mint+)", CenteringCalculator.cgcCenteringCeiling(58.0, 75.0, hasBack = true))

        // TAG 10P <= 51/49 front, TAG 10 GM <= 55/45 front
        assertEquals("TAG 10 (Pristine)", CenteringCalculator.tagCenteringCeiling(51.0, 54.0, hasBack = true))
        assertEquals("TAG 10 (Gem Mint)", CenteringCalculator.tagCenteringCeiling(55.0, 70.0, hasBack = true))
        assertEquals("TAG 9 (Mint)", CenteringCalculator.tagCenteringCeiling(58.0, 70.0, hasBack = true))
    }

    @Test
    fun bgsLowestSubgradeAnchorRuleCapsOverallGrade() {
        // 10 / 10 / 10 / 8.5 -> average is 9.625, but anchored at 8.5 + 0.5 = 9.0!
        assertEquals(9.0, CenteringCalculator.bgsOverallWithAnchorRule(10.0, 10.0, 10.0, 8.5), 0.001)
        // Three 10s + one 9.5 -> 10.0 Gold Pristine
        assertEquals(10.0, CenteringCalculator.bgsOverallWithAnchorRule(10.0, 10.0, 10.0, 9.5), 0.001)
        // Three 9.5s + one 9.0 -> 9.5 Gem Mint
        assertEquals(9.5, CenteringCalculator.bgsOverallWithAnchorRule(9.5, 9.5, 9.5, 9.0), 0.001)
    }

    @Test
    fun allFiveGraderCeilingsAndProbabilitiesNormalizeToOne() {
        val estimate = CenteringCalculator.estimateGradeOffline(
            CenteringInput(
                frontLeftPct = 50.0,
                frontTopPct = 50.0,
                backLeftPct = 50.0,
                backTopPct = 50.0,
                hasBackMeasurement = true,
            ),
            DefectInputs(
                cornersScore = 9.5,
                edgesScore = 9.5,
                surfaceScore = 9.5,
                hasRakingLight = true,
            ),
        )
        assertEquals(10, estimate.projectedPsaGrade)
        assertEquals("HIGH", estimate.confidence)
        assertTrue(estimate.centeringSummary.ceilings.getValue("BGS").contains("Black Label"))
        assertTrue(estimate.centeringSummary.ceilings.getValue("TAG").contains("Pristine"))
        assertEquals(1.0, estimate.gradeProbabilities.values.sum(), 0.0001)
    }

    @Test
    fun offlineRoiIncludesFixedFeeTagZeroUpchargeAndUpdatedDefaults() {
        val defaults = UserFeeSettings()
        assertEquals(20.0, defaults.cgcEconomyFee, 0.001)
        assertEquals(29.95, defaults.tagStandardFee, 0.001)

        val identity = CenteringCalculator.parseOcrOffline(
            "© 2023 Panini Prizm #136 NBA Guard"
        )
        assertEquals(2023, identity.year)
        assertEquals("Panini", identity.maker)
        assertEquals("Prizm", identity.setName)
        assertEquals("136", identity.cardNumber)
        assertEquals(Sport.BASKETBALL, identity.sport)

        val roi = CenteringCalculator.evaluateRoiOffline(
            probabilities = mapOf("PSA_10" to 0.60, "PSA_9" to 0.35, "PSA_8" to 0.05, "PSA_7_OR_LESS" to 0.0),
            rawValueUsd = 90.0,
            gradedValuesUsd = mapOf("PSA_10" to 450.0, "PSA_9" to 160.0),
            sellingFeePct = 0.1325,
            personalCollectionHold = false,
            shippingTotalUsd = 20.0,
            batchSize = 1,
            fees = listOf(
                GraderTierFee("PSA", "Value", 39.99, 500.0),
                GraderTierFee("CGC", "Economy", 20.0, 1000.0),
                GraderTierFee("TAG", "Value", 29.95, null),
            ),
        )
        assertEquals("GRADE_IT", roi.verdict)
        // Net raw includes 13.25% + $0.40 eBay fixed order fee: 90 * (1 - 0.1325) - 0.40 = 77.675 -> 77.68
        assertEquals(77.68, roi.netRawUsd ?: 0.0, 0.01)

        // Verify TAG keeps flat $29.95 fee (zero value upcharge) even when PSA 10 exceeds $1,000,
        // while PSA Value reflects probabilistic upcharge when higher PSA tiers exist
        val highValRoi = CenteringCalculator.evaluateRoiOffline(
            probabilities = mapOf("PSA_10" to 0.50, "PSA_9" to 0.50, "PSA_8" to 0.0, "PSA_7_OR_LESS" to 0.0),
            rawValueUsd = 200.0,
            gradedValuesUsd = mapOf("PSA_10" to 1200.0, "PSA_9" to 400.0),
            sellingFeePct = 0.1325,
            personalCollectionHold = false,
            shippingTotalUsd = 20.0,
            batchSize = 1,
            fees = listOf(
                GraderTierFee("PSA", "Value", 39.99, 500.0),
                GraderTierFee("PSA", "Priority", 79.99, 1500.0),
                GraderTierFee("TAG", "Value", 29.95, null),
            ),
        )
        val psaValueRow = highValRoi.breakdowns.first { it.grader == "PSA" && it.tierName == "Value" }
        val tagRow = highValRoi.breakdowns.first { it.grader == "TAG" }
        assertTrue("Expected probabilistic upcharge on PSA Value", psaValueRow.gradingFeeUsd > 39.99)
        assertEquals(29.95, tagRow.gradingFeeUsd, 0.001)
    }

    @Test
    fun offlineDeepLinksMatchCompCleanerParity() {
        val identity = CardIdentity(
            playerName = "Connor McDavid",
            sport = Sport.HOCKEY,
            year = 2015,
            maker = "Upper Deck",
            setName = "Young Guns",
            cardNumber = "#201",
            tcdbPid = 49927,
        )
        val links = CenteringCalculator.buildFreeDeepLinks(identity)
        assertEquals("https://130point.com/sales/", links["130point_sales"])
        assertTrue(links.getValue("ebay_sold_raw").contains("&_sacat=261328"))
        assertTrue(links.getValue("ebay_sold_psa10").contains("&_sacat=261328"))
        assertTrue(links.getValue("ebay_sold_psa9").contains("&_sacat=261328"))
        assertEquals("https://www.gemrate.com/universal-search", links["gemrate_pop"])
        assertTrue(links.getValue("comc").startsWith("https://www.comc.com/Cards/="))
        assertTrue(links.getValue("sportscardspro_web").startsWith("https://www.sportscardspro.com/search-products?q="))
        assertTrue(links.getValue("tcdb_checklist").contains("SearchCategory=Hockey"))
        assertFalse(links.getValue("tcdb_checklist").contains("SearchCategory=All"))
        assertEquals("https://www.tcdb.com/ViewAll.cfm/sp/Hockey/year/2015", links["tcdb_year_sets"])
        assertTrue(links.getValue("tcdb_player").startsWith("https://www.tcdb.com/Person.cfm/pid/49927/"))
    }
}
