package com.cardscrape.app

import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.vision.CardGeometryProcessor
import com.cardscrape.app.vision.TcdbLinkHelper
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TcdbLinkHelperTest {

    @Test
    fun sportCategoryNeverUsesAll() {
        assertEquals("Baseball", TcdbLinkHelper.sportToTcdbCategory(Sport.BASEBALL))
        assertEquals("Basketball", TcdbLinkHelper.sportToTcdbCategory(Sport.BASKETBALL))
        assertEquals("Football", TcdbLinkHelper.sportToTcdbCategory(Sport.FOOTBALL))
        assertEquals("Hockey", TcdbLinkHelper.sportToTcdbCategory(Sport.HOCKEY))
        assertEquals("Multi-Sport", TcdbLinkHelper.sportToTcdbCategory(Sport.UNKNOWN))

        val unknownLinks = TcdbLinkHelper.buildTcdbDeepLinks(
            CardIdentity(playerName = "Mystery Player", sport = Sport.UNKNOWN)
        )
        unknownLinks.values.forEach { url ->
            assertFalse("Must never emit invalid SearchCategory=All: $url", url.contains("SearchCategory=All"))
        }
        assertTrue(unknownLinks.getValue("tcdb_checklist").contains("SearchCategory=Multi-Sport"))
    }

    @Test
    fun buildsPrecisionWikidataPlayerAndYearSetDeepLinks() {
        val identity = CardIdentity(
            playerName = "Shohei Ohtani",
            sport = Sport.BASEBALL,
            year = 2024,
            maker = "Topps",
            setName = "Topps Chrome",
            cardNumber = "#1",
            isRookie = true,
            tcdbPid = 51878,
        )

        val links = TcdbLinkHelper.buildTcdbDeepLinks(identity)

        assertEquals(
            "https://www.tcdb.com/ViewAll.cfm/sp/Baseball/year/2024",
            links["tcdb_year_sets"],
        )
        assertEquals(
            "https://www.tcdb.com/Person.cfm/pid/51878/col/1/yea/2024/Shohei-Ohtani?sTeam=&sCardNum=1&sNote=RC&sSetName=&sBrand=",
            links["tcdb_player"],
        )
        assertTrue(links.getValue("tcdb_checklist").contains("SearchCategory=Baseball"))
        assertFalse(links.getValue("tcdb_checklist").contains("%231"))
        assertEquals("https://www.tcdb.com/ImageSearch.cfm", links["tcdb_image_search"])
    }

    @Test
    fun buildsExactSetAndCardSubpagesWhenSidAndCidLinked() {
        val identity = CardIdentity(
            playerName = "Shohei Ohtani",
            sport = Sport.BASEBALL,
            year = 2026,
            maker = "Topps",
            setName = "Topps Chrome",
            cardNumber = "1",
            tcdbSid = 654047,
            tcdbCid = 38487072,
        )

        val links = TcdbLinkHelper.buildTcdbDeepLinks(identity)
        assertEquals("https://www.tcdb.com/ViewCard.cfm/sid/654047/cid/38487072", links["tcdb_view_card"])
        assertEquals("https://www.tcdb.com/Price.cfm/sid/654047/cid/38487072", links["tcdb_card_price"])
        assertEquals("https://www.tcdb.com/Checklist.cfm/sid/654047", links["tcdb_checklist"])
        assertEquals("https://www.tcdb.com/Inserts.cfm/sid/654047", links["tcdb_parallels"])
        assertEquals("https://www.tcdb.com/Errors.cfm/sid/654047", links["tcdb_errors"])
        assertEquals("https://www.tcdb.com/Rookies.cfm/sid/654047", links["tcdb_rookies"])
        assertEquals("https://www.tcdb.com/Gallery.cfm/sid/654047", links["tcdb_gallery"])
    }

    @Test
    fun parsesTcdbCardSetPersonAndAnchoredUrlsOffline() {
        val card = TcdbLinkHelper.parseTcdbUrl(
            "https://www.tcdb.com/ViewCard.cfm/sid/654047/cid/38487072/2026-Topps-Chrome-1-Shohei-Ohtani"
        )
        assertNotNull(card)
        assertEquals(654047, card?.sid)
        assertEquals(38487072, card?.cid)
        assertEquals("2026-Topps-Chrome-1-Shohei-Ohtani", card?.slug)

        val price = TcdbLinkHelper.parseTcdbUrl(
            "https://www.tcdb.com/Price.cfm/sid/661316/cid/38488057/2024-Topps-Update"
        )
        assertEquals(661316, price?.sid)
        assertEquals(38488057, price?.cid)

        val anchoredChecklist = TcdbLinkHelper.parseTcdbUrl(
            "https://www.tcdb.com/Checklist.cfm/sid/661316/2024-Topps?PageIndex=1#38488057"
        )
        assertEquals(661316, anchoredChecklist?.sid)
        assertEquals(38488057, anchoredChecklist?.cid)

        val inserts = TcdbLinkHelper.parseTcdbUrl("www.tcdb.com/Inserts.cfm/sid/654047/2026-Topps-Chrome")
        assertEquals(654047, inserts?.sid)
        assertNull(inserts?.cid)

        val person = TcdbLinkHelper.parseTcdbUrl(
            "https://www.tcdb.com/Person.cfm/pid/51878/col/1/yea/2024/Shohei-Ohtani?sTeam=&sCardNum=1"
        )
        assertEquals(51878, person?.pid)
        assertEquals("Shohei-Ohtani", person?.slug)

        val printCenter = TcdbLinkHelper.parseTcdbUrl(
            "https://www.tcdb.com/PrintCenter.cfm?Report=PrintChecklist&SetID=654047"
        )
        assertEquals(654047, printCenter?.sid)

        assertNull(TcdbLinkHelper.parseTcdbUrl("https://www.ebay.com/itm/1234567890"))
        assertNull(TcdbLinkHelper.parseTcdbUrl("   "))
    }

    @Test
    fun buildsClean130PointQueryWithoutBooleansOrHash() {
        val identity = CardIdentity(
            playerName = "Victor Wembanyama",
            sport = Sport.BASKETBALL,
            year = 2023,
            maker = "Panini",
            setName = "Prizm",
            cardNumber = "#136",
            parallel = "Silver Prizm",
        )
        val q = TcdbLinkHelper.build130PointClipboardQuery(identity)
        assertEquals("2023 Panini Prizm Victor Wembanyama 136 Silver Prizm", q)
        assertFalse(q.contains("-PSA"))
        assertFalse(q.contains("#"))
    }

    @Test
    fun buildsCertVerificationDeepLinksForAllFiveGraders() {
        assertEquals(
            "https://www.psacard.com/cert/84512345",
            TcdbLinkHelper.buildCertVerifyUrl("PSA", "84512345"),
        )
        assertEquals(
            "https://gosgc.com/cert-code-lookup",
            TcdbLinkHelper.buildCertVerifyUrl("SGC", "1234567"),
        )
        assertEquals(
            "https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id=0012345678",
            TcdbLinkHelper.buildCertVerifyUrl("BGS", "0012345678"),
        )
        assertEquals(
            "https://www.cgccards.com/certlookup/4321098/",
            TcdbLinkHelper.buildCertVerifyUrl("CGC", "4321098"),
        )
        assertEquals(
            "https://my.taggrading.com/card/M9956859",
            TcdbLinkHelper.buildCertVerifyUrl("TAG", "M9956859"),
        )
        // Auto-infers TAG when grader is null and cert matches ^[A-Z]\d{7}$
        assertEquals(
            "https://my.taggrading.com/card/M9956859",
            TcdbLinkHelper.buildCertVerifyUrl(null, "m9956859"),
        )
        assertNull(TcdbLinkHelper.buildCertVerifyUrl("PSA", "  "))
    }

    @Test
    fun fullResQuadCornerCropRectsPreserveMacroResolutionAndOrder() {
        val quad = listOf(
            180.0 to 160.0,   // tl
            1420.0 to 180.0,  // tr
            1400.0 to 1920.0, // br
            160.0 to 1900.0,  // bl
        )
        val rects = CardGeometryProcessor.computeFullResCornerCropRects(
            roiWidth = 1600,
            roiHeight = 2100,
            quadCorners = quad,
        )
        assertEquals(listOf("tl", "tr", "br", "bl"), rects.map { it.tag })
        // Much higher resolution than the old 750x1050 crops (which were ~165x189)
        rects.forEach { r ->
            assertTrue("Expected full-res crop width > 250, got ${r.width}", r.width > 250)
            assertTrue("Expected full-res crop height > 300, got ${r.height}", r.height > 300)
            assertTrue(r.x >= 0 && r.x + r.width <= 1600)
            assertTrue(r.y >= 0 && r.y + r.height <= 2100)
        }
    }
}
