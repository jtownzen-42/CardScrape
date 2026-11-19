package com.cardscrape.app

import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.GraderTierFee
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.vision.CenteringCalculator
import org.junit.Assert.assertEquals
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
    fun allFourGraderCeilingsAndProbabilitiesNormalizeToOne() {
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
        assertEquals(1.0, estimate.gradeProbabilities.values.sum(), 0.0001)
    }

    @Test
    fun offlineRoiAndOcrParserWorkAtZeroCost() {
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
            fees = listOf(GraderTierFee("PSA", "Value", 39.99, 500.0)),
        )
        assertEquals("GRADE_IT", roi.verdict)
    }
}
