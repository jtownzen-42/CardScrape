package com.cardscrape.app.vision

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.browser.customtabs.CustomTabsIntent
import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.Sport
import java.net.URLEncoder

data class ParsedTcdbIds(
    val pid: Int? = null,
    val sid: Int? = null,
    val cid: Int? = null,
    val slug: String? = null,
)

/**
 * Sanctioned, zero-scraping TCDB deep-link builder, pure client-side TCDB URL parser,
 * Chrome Custom Tabs launcher, 130point clipboard helper, and slab cert verification links.
 */
object TcdbLinkHelper {

    const val DEFAULT_130POINT_SALES_URL = "https://130point.com/sales/"
    const val DEFAULT_GEMRATE_URL = "https://www.gemrate.com/universal-search"
    const val TCDB_IMAGE_SEARCH_URL = "https://www.tcdb.com/ImageSearch.cfm"

    private const val TCDB_CSE_PARAMS =
        "cx=partner-pub-2387250451295121%3Ahes0ib-44xp&cof=FORID%3A10&ie=ISO-8859-1"

    private val NON_SLUG_CHARS = Regex("""[^A-Za-z0-9\s\-]""")
    private val WHITESPACE = Regex("""\s+""")

    // Pure client-side regexes for tcdb.com URLs — zero network requests to TCDB
    private val TCDB_HOST_REGEX = Regex("""(?:^|://|//)(?:[\w-]+\.)*tcdb\.com/""", RegexOption.IGNORE_CASE)
    private val TCDB_CARD_URL = Regex(
        """tcdb\.com/(?:ViewCard|Price)\.cfm/sid/(\d+)/cid/(\d+)(?:/([^?#\s]+))?""",
        RegexOption.IGNORE_CASE,
    )
    private val TCDB_SET_URL = Regex(
        """tcdb\.com/(?:ViewSet|Checklist|ChecklistByName|ChecklistByLastName|ChecklistByAge|Inserts|Errors|Rookies|Gallery|Prices|GlossaryS|Packaging|SellSheets|ViewTeams)\.cfm/sid/(\d+)(?:/([^?#\s]+))?(?:[^#\s]*#(\d+))?""",
        RegexOption.IGNORE_CASE,
    )
    private val TCDB_PRINT_SET_URL = Regex(
        """tcdb\.com/(?:PrintCenter|PrintChecklist|ViewAllExp)\.cfm\?[^\s#]*SetID=(\d+)""",
        RegexOption.IGNORE_CASE,
    )
    private val TCDB_PERSON_URL = Regex(
        """tcdb\.com/Person\.cfm/pid/(\d+)(?:/col/\d+/yea/\d+)?(?:/([^?#\s]+))?""",
        RegexOption.IGNORE_CASE,
    )

    private val TAG_CERT_PATTERN = Regex("""^[A-Za-z]\d{7}$""")
    private val SGC_LEGACY_CERT_PATTERN = Regex("""^\d{7}-\d{3}$""")
    private val TEN_DIGIT_CERT_PATTERN = Regex("""^\d{10}$""")

    /**
     * Exact valid TCDB <select name="SearchCategory"> values (NEVER "All").
     */
    fun sportToTcdbCategory(sport: Sport): String = when (sport) {
        Sport.BASEBALL -> "Baseball"
        Sport.BASKETBALL -> "Basketball"
        Sport.FOOTBALL -> "Football"
        Sport.HOCKEY -> "Hockey"
        Sport.UNKNOWN -> "Multi-Sport"
    }

    fun buildSlug(text: String): String {
        val cleaned = NON_SLUG_CHARS.replace(text.trim(), "")
        return WHITESPACE.replace(cleaned, "-").trim('-')
    }

    fun buildSearchUrl(sport: Sport, query: String): String {
        val cat = URLEncoder.encode(sportToTcdbCategory(sport), "UTF-8").replace("+", "%20")
        val encodedQuery = URLEncoder.encode(query.trim(), "UTF-8")
        return "https://www.tcdb.com/Search.cfm?SearchCategory=$cat&$TCDB_CSE_PARAMS&q=$encodedQuery"
    }

    /**
     * Build tiered, sport-scoped TCDB deep links ($0/mo, zero scraping).
     */
    fun buildTcdbDeepLinks(identity: CardIdentity): Map<String, String> {
        val links = linkedMapOf<String, String>()
        val sport = identity.sport
        val sportCategory = sportToTcdbCategory(sport)
        val cleanNum = identity.cardNumber.trim().trimStart('#')

        // 1. Exact linked TCDB Card & Set subpages (highest precision)
        val sid = identity.tcdbSid
        if (sid != null && sid > 0) {
            val cid = identity.tcdbCid
            if (cid != null && cid > 0) {
                links["tcdb_view_card"] = "https://www.tcdb.com/ViewCard.cfm/sid/$sid/cid/$cid"
                links["tcdb_card_price"] = "https://www.tcdb.com/Price.cfm/sid/$sid/cid/$cid"
            }
            links["tcdb_checklist"] = "https://www.tcdb.com/Checklist.cfm/sid/$sid"
            links["tcdb_parallels"] = "https://www.tcdb.com/Inserts.cfm/sid/$sid"
            links["tcdb_errors"] = "https://www.tcdb.com/Errors.cfm/sid/$sid"
            links["tcdb_rookies"] = "https://www.tcdb.com/Rookies.cfm/sid/$sid"
            links["tcdb_gallery"] = "https://www.tcdb.com/Gallery.cfm/sid/$sid"
        }

        // 2. Sport-scoped Card Search (strips leading '#' so TCDB matches checklist rows cleanly)
        val cardParts = buildList {
            identity.year?.let { add(it.toString()) }
            if (identity.maker.isNotBlank()) add(identity.maker.trim())
            if (identity.setName.isNotBlank()) add(identity.setName.trim())
            if (identity.playerName.isNotBlank()) add(identity.playerName.trim())
            if (cleanNum.isNotBlank()) add(cleanNum)
        }
        val cardQuery = cardParts.joinToString(" ").ifBlank { CenteringCalculator.buildBaseQuery(identity) }
        if ("tcdb_checklist" !in links) {
            links["tcdb_checklist"] = buildSearchUrl(sport, cardQuery)
        }

        // 3. Sport-scoped Set / Parallels finder (omits player & card # to target parent ViewSet)
        val setParts = buildList {
            identity.year?.let { add(it.toString()) }
            if (identity.maker.isNotBlank()) add(identity.maker.trim())
            if (identity.setName.isNotBlank()) add(identity.setName.trim())
        }
        val setQuery = setParts.joinToString(" ")
        if (setQuery.isNotBlank() && "tcdb_parallels" !in links) {
            links["tcdb_set_search"] = buildSearchUrl(sport, setQuery)
        }

        // 4. Deterministic Sport + Year Set Index (always uses 4-digit start year YYYY)
        if (sport != Sport.UNKNOWN && identity.year != null) {
            links["tcdb_year_sets"] = "https://www.tcdb.com/ViewAll.cfm/sp/$sportCategory/year/${identity.year}"
        }

        // 5. Precision Player Page via Wikidata P5421 (or pasted Person.cfm URL)
        val pid = identity.tcdbPid
        if (pid != null && pid > 0) {
            val slug = buildSlug(identity.playerName).ifBlank { "Player" }
            val yearSeg = identity.year?.toString() ?: "0"
            val note = when {
                identity.isRookie -> "RC"
                identity.isAuto -> "AU"
                else -> ""
            }
            val qs = "sTeam=&sCardNum=${URLEncoder.encode(cleanNum, "UTF-8")}" +
                "&sNote=${URLEncoder.encode(note, "UTF-8")}&sSetName=&sBrand="
            links["tcdb_player"] = "https://www.tcdb.com/Person.cfm/pid/$pid/col/1/yea/$yearSeg/$slug?$qs"
        } else if (identity.playerName.isNotBlank()) {
            links["tcdb_player"] = buildSearchUrl(sport, identity.playerName.trim())
        }

        // 6. Official TCDB Reverse Image Search fallback
        links["tcdb_image_search"] = TCDB_IMAGE_SEARCH_URL

        return links
    }

    /**
     * Pure client-side regex parser extracting pid, sid, and cid from any pasted/shared tcdb.com URL.
     * Performs ZERO network calls.
     */
    fun parseTcdbUrl(rawUrl: String): ParsedTcdbIds? {
        val trimmed = rawUrl.trim()
        if (trimmed.isBlank()) return null
        val normalized = if (!trimmed.contains("://") && trimmed.contains("tcdb.com/", ignoreCase = true)) {
            "https://$trimmed"
        } else {
            trimmed
        }
        if (!TCDB_HOST_REGEX.containsMatchIn(normalized)) return null

        TCDB_CARD_URL.find(normalized)?.let { match ->
            val sid = match.groupValues[1].toIntOrNull()
            val cid = match.groupValues[2].toIntOrNull()
            val slug = match.groupValues.getOrNull(3)?.takeIf { it.isNotBlank() }
            if (sid != null || cid != null) {
                return ParsedTcdbIds(sid = sid, cid = cid, slug = slug)
            }
        }

        TCDB_SET_URL.find(normalized)?.let { match ->
            val sid = match.groupValues[1].toIntOrNull()
            val slug = match.groupValues.getOrNull(2)?.takeIf { it.isNotBlank() }
            val anchoredCid = match.groupValues.getOrNull(3)?.toIntOrNull()
            if (sid != null) {
                return ParsedTcdbIds(sid = sid, cid = anchoredCid, slug = slug)
            }
        }

        TCDB_PRINT_SET_URL.find(normalized)?.let { match ->
            val sid = match.groupValues[1].toIntOrNull()
            if (sid != null) {
                return ParsedTcdbIds(sid = sid)
            }
        }

        TCDB_PERSON_URL.find(normalized)?.let { match ->
            val pid = match.groupValues[1].toIntOrNull()
            val slug = match.groupValues.getOrNull(2)?.takeIf { it.isNotBlank() }
            if (pid != null) {
                return ParsedTcdbIds(pid = pid, slug = slug)
            }
        }

        return null
    }

    /**
     * Clean space-separated query for 130point (and GemRate): omits leading '#', '-PSA',
     * and boolean operators which 130point's AJAX search does not parse reliably.
     */
    fun build130PointClipboardQuery(identity: CardIdentity): String {
        val parts = buildList {
            identity.year?.let { add(it.toString()) }
            if (identity.maker.isNotBlank()) add(identity.maker.trim())
            if (identity.setName.isNotBlank()) add(identity.setName.trim())
            if (identity.playerName.isNotBlank()) add(identity.playerName.trim())
            val cleanNum = identity.cardNumber.trim().trimStart('#')
            if (cleanNum.isNotBlank()) add(cleanNum)
            if (
                identity.parallel.isNotBlank() &&
                !identity.parallel.equals("Base", ignoreCase = true) &&
                !identity.parallel.equals("Unknown", ignoreCase = true)
            ) {
                add(identity.parallel.trim())
            }
        }
        return parts.joinToString(" ").ifBlank { "sports card" }
    }

    /**
     * Infer grader label from explicit grader field or standard cert number format.
     */
    fun inferGraderFromCert(grader: String?, cert: String): String {
        val cleanGrader = grader?.trim()?.uppercase().orEmpty()
        if (cleanGrader.isNotBlank()) {
            return when (cleanGrader) {
                "BECKETT", "BVG", "BCCG" -> "BGS"
                "CSG" -> "CGC"
                else -> cleanGrader
            }
        }
        val cleanCert = cert.trim()
        return when {
            TAG_CERT_PATTERN.matches(cleanCert) -> "TAG"
            SGC_LEGACY_CERT_PATTERN.matches(cleanCert) -> "SGC"
            TEN_DIGIT_CERT_PATTERN.matches(cleanCert) -> "BGS"
            else -> "PSA"
        }
    }

    /**
     * Official sanctioned cert-verification deep links for PSA, SGC, BGS, CGC, and TAG.
     */
    fun buildCertVerifyUrl(grader: String?, cert: String?): String? {
        val cleanCert = cert?.trim().orEmpty()
        if (cleanCert.isBlank()) return null
        val resolvedGrader = inferGraderFromCert(grader, cleanCert)
        val encodedCert = URLEncoder.encode(cleanCert, "UTF-8")
        return when (resolvedGrader) {
            "PSA" -> "https://www.psacard.com/cert/$encodedCert"
            "SGC" -> "https://gosgc.com/cert-code-lookup"
            "BGS" -> "https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id=$encodedCert"
            "CGC" -> "https://www.cgccards.com/certlookup/$encodedCert/"
            "TAG" -> "https://my.taggrading.com/card/${URLEncoder.encode(cleanCert.uppercase(), "UTF-8")}"
            else -> "https://www.psacard.com/cert/$encodedCert"
        }
    }

    /**
     * Open a URL inside Chrome Custom Tabs (sharing the user's real Chrome session/cookies
     * and returning in 1 tap), falling back gracefully to Intent.ACTION_VIEW.
     */
    fun openInCustomTab(context: Context, url: String) {
        val uri = Uri.parse(url)
        try {
            val customTabsIntent = CustomTabsIntent.Builder()
                .setShowTitle(true)
                .build()
            customTabsIntent.launchUrl(context, uri)
        } catch (_: Exception) {
            runCatching {
                context.startActivity(Intent(Intent.ACTION_VIEW, uri))
            }
        }
    }

    fun copyToClipboard(context: Context, label: String, text: String) {
        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        clipboard?.setPrimaryClip(ClipData.newPlainText(label, text))
    }

    /**
     * Copy clean space-separated query (no -PSA booleans) to clipboard, show a brief toast,
     * and open 130point.com/sales/ in a Chrome Custom Tab.
     */
    fun copyAndOpen130Point(
        context: Context,
        identity: CardIdentity,
        salesUrl: String = DEFAULT_130POINT_SALES_URL,
    ): String {
        val query = build130PointClipboardQuery(identity)
        copyToClipboard(context, "130point card query", query)
        Toast.makeText(context, "Copied \"$query\" — paste in 130point", Toast.LENGTH_SHORT).show()
        openInCustomTab(context, salesUrl)
        return query
    }

    /**
     * Copy clean card query to clipboard and open GemRate Universal Search in a Chrome Custom Tab.
     */
    fun copyAndOpenGemRate(
        context: Context,
        identity: CardIdentity,
        gemRateUrl: String = DEFAULT_GEMRATE_URL,
    ): String {
        val query = build130PointClipboardQuery(identity)
        copyToClipboard(context, "GemRate pop query", query)
        Toast.makeText(context, "Copied \"$query\" — paste in GemRate", Toast.LENGTH_SHORT).show()
        openInCustomTab(context, gemRateUrl)
        return query
    }
}
