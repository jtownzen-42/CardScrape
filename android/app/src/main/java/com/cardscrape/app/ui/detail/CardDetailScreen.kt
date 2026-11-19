package com.cardscrape.app.ui.detail

import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.ui.CardScrapeUiState
import com.cardscrape.app.ui.ScanSlot
import com.cardscrape.app.vision.CenteringCalculator
import com.cardscrape.app.vision.TcdbLinkHelper
import kotlin.math.round

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CardDetailScreen(
    uiState: CardScrapeUiState,
    onBack: () -> Unit,
    onUpdateIdentity: ((CardIdentity) -> CardIdentity) -> Unit,
    onUpdateCenteringAndDefects: (CenteringInput, DefectInputs) -> Unit,
    onAiInspectCorners: () -> Unit,
    onRetakeSlot: (ScanSlot) -> Unit,
    onRefreshComps: () -> Unit,
    onUpdateManualPrices: (String, String, String) -> Unit,
    onUpdateNotes: (String) -> Unit,
    onSaveToVault: () -> Unit,
    onLinkTcdbUrl: ((String) -> Boolean)? = null,
    onSetBetaCropStatus: (String) -> Unit = {},
    onSetBetaKnownSlabGrade: (String) -> Unit = {},
    onToggleBetaDefectTag: (String) -> Unit = {},
    onSetBetaVerdictAgreement: (String) -> Unit = {},
    onSaveToVaultAndSendBeta: () -> Unit = {},
) {
    val context = LocalContext.current
    val identity = uiState.identity
    val centering = uiState.centering
    val defects = uiState.defects
    val grade = uiState.gradeEstimate
    val roi = uiState.roiResponse

    // 4 visual caliper border fractions (fraction of card width/height from each edge to inner printed border)
    val initSumX = 0.16f
    val initSumY = 0.14f
    var leftBorderFrac by remember(uiState.frontCapture?.imagePath) {
        mutableFloatStateOf(((centering.frontLeftPct / 100.0).toFloat() * initSumX).coerceIn(0.02f, 0.28f))
    }
    var rightBorderFrac by remember(uiState.frontCapture?.imagePath) {
        mutableFloatStateOf((((100.0 - centering.frontLeftPct) / 100.0).toFloat() * initSumX).coerceIn(0.02f, 0.28f))
    }
    var topBorderFrac by remember(uiState.frontCapture?.imagePath) {
        mutableFloatStateOf(((centering.frontTopPct / 100.0).toFloat() * initSumY).coerceIn(0.02f, 0.28f))
    }
    var bottomBorderFrac by remember(uiState.frontCapture?.imagePath) {
        mutableFloatStateOf((((100.0 - centering.frontTopPct) / 100.0).toFloat() * initSumY).coerceIn(0.02f, 0.28f))
    }

    fun pushBorderCalipers(l: Float, r: Float, t: Float, b: Float) {
        val lrPct = round(((l / (l + r).coerceAtLeast(0.001f)) * 100.0) * 10.0) / 10.0
        val tbPct = round(((t / (t + b).coerceAtLeast(0.001f)) * 100.0) * 10.0) / 10.0
        onUpdateCenteringAndDefects(
            centering.copy(frontLeftPct = lrPct, frontTopPct = tbPct),
            defects,
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.weight(1f),
            ) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                }
                Text(
                    "Card Evaluation & EV",
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                )
            }
            Button(
                onClick = onSaveToVault,
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
            ) {
                Icon(Icons.Default.Save, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(6.dp))
                Text("Save", maxLines = 1)
            }
        }

        // Warnings banner
        if (uiState.identifyWarnings.isNotEmpty()) {
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
                Column(modifier = Modifier.padding(10.dp)) {
                    uiState.identifyWarnings.forEach { warn ->
                        Text("• $warn", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }

        // 1. Worth Grading? ROI Verdict Banner
        if (roi != null) {
            val bannerColor = when (roi.verdict) {
                "GRADE_IT" -> Color(0xFF14532D)
                "BORDERLINE_GEM_OR_BUST" -> Color(0xFF713F12)
                "KEEP_RAW" -> Color(0xFF7F1D1D)
                else -> MaterialTheme.colorScheme.surfaceVariant
            }
            Card(
                colors = CardDefaults.cardColors(containerColor = bannerColor),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        text = roi.verdict.replace('_', ' '),
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                    )
                    Text(
                        text = roi.headline,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                    )
                    roi.rationale.forEach { line ->
                        Text("• $line", style = MaterialTheme.typography.bodySmall)
                    }
                    if (roi.breakdowns.isNotEmpty()) {
                        HorizontalDivider(modifier = Modifier.padding(vertical = 4.dp))
                        roi.breakdowns.take(4).forEach { tier ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                Text(
                                    "${tier.grader} ${tier.tierName} ($${"%.0f".format(tier.gradingFeeUsd)})",
                                    style = MaterialTheme.typography.bodySmall,
                                )
                                Text(
                                    "Net $${"%.2f".format(tier.netIfGradedUsd)} (${"%+.2f".format(tier.gradingAdvantageUsd)})",
                                    style = MaterialTheme.typography.bodySmall,
                                    fontWeight = FontWeight.SemiBold,
                                )
                            }
                        }
                    }
                }
            }
        }

        // 2. Identity & Parallel Confirmation
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "Card Identity (${identity.sourceProvider})",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                )

                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf(Sport.BASEBALL, Sport.BASKETBALL, Sport.FOOTBALL, Sport.HOCKEY).forEach { sp ->
                        FilterChip(
                            selected = identity.sport == sp,
                            onClick = { onUpdateIdentity { it.copy(sport = sp) } },
                            label = { Text(sp.name) },
                        )
                    }
                }

                OutlinedTextField(
                    value = identity.playerName,
                    onValueChange = { v -> onUpdateIdentity { it.copy(playerName = v) } },
                    label = { Text("Player Name") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = identity.year?.toString() ?: "",
                        onValueChange = { v -> onUpdateIdentity { it.copy(year = v.toIntOrNull()) } },
                        label = { Text("Year") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.weight(0.8f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = identity.maker,
                        onValueChange = { v -> onUpdateIdentity { it.copy(maker = v) } },
                        label = { Text("Maker") },
                        modifier = Modifier.weight(1.2f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = identity.cardNumber,
                        onValueChange = { v -> onUpdateIdentity { it.copy(cardNumber = v) } },
                        label = { Text("Card #") },
                        modifier = Modifier.weight(0.8f),
                        singleLine = true,
                    )
                }

                OutlinedTextField(
                    value = identity.setName,
                    onValueChange = { v -> onUpdateIdentity { it.copy(setName = v) } },
                    label = { Text("Set / Brand (e.g. Topps Chrome, Prizm, Young Guns)") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )

                Text("Parallel / Variation (1-Tap Disambiguation):", style = MaterialTheme.typography.labelMedium)
                val allParallels = (identity.parallelCandidates + listOf(
                    "Base", "Refractor", "Gold Refractor", "Silver Prizm", "Holo"
                )).distinct()
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    allParallels.forEach { p ->
                        FilterChip(
                            selected = identity.parallel == p,
                            onClick = { onUpdateIdentity { it.copy(parallel = p) } },
                            label = { Text(p) },
                        )
                    }
                }
                OutlinedTextField(
                    value = identity.parallel,
                    onValueChange = { v -> onUpdateIdentity { it.copy(parallel = v) } },
                    label = { Text("Custom Parallel") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )

                // 1-tap Slab Cert verification (PSA / SGC / BGS / CGC / TAG) via Chrome Custom Tabs
                val certUrl = TcdbLinkHelper.buildCertVerifyUrl(identity.slabGrader, identity.slabCert)
                if (certUrl != null && !identity.slabCert.isNullOrBlank()) {
                    val certGrader = TcdbLinkHelper.inferGraderFromCert(identity.slabGrader, identity.slabCert)
                    OutlinedButton(
                        onClick = { TcdbLinkHelper.openInCustomTab(context, certUrl) },
                        modifier = Modifier.fillMaxWidth(),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    ) {
                        Icon(Icons.Default.VerifiedUser, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp))
                        Text("Verify $certGrader Slab Cert #${identity.slabCert}", maxLines = 1)
                    }
                }

                // Surface PSA Population / Gem Rate prior & linked TCDB IDs when present
                val metadataBadges = buildList {
                    if (identity.psaTotalPop != null) {
                        val gemStr = identity.psaGemRate?.let { " • Gem ${"%.1f".format(it * 100)}%" } ?: ""
                        add("PSA Pop: ${identity.psaTotalPop}$gemStr")
                    }
                    val tcdbParts = listOfNotNull(
                        identity.tcdbPid?.let { "pid $it" },
                        identity.tcdbSid?.let { "sid $it" },
                        identity.tcdbCid?.let { "cid $it" },
                    )
                    if (tcdbParts.isNotEmpty()) {
                        add("TCDB Linked: ${tcdbParts.joinToString(" / ")}")
                    }
                }
                if (metadataBadges.isNotEmpty()) {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        metadataBadges.forEach { badge ->
                            Text(
                                text = badge,
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.primary,
                                modifier = Modifier
                                    .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(6.dp))
                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                            )
                        }
                    }
                }
            }
        }

        // 3. Interactive Visual 4-Border Calipers, 4-Corner Loupe & Grade Estimation
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        "Pre-Grade Estimate",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.weight(1f),
                    )
                    Text(
                        text = "${grade.projectedLabel} • ${grade.confidence}",
                        color = Color(0xFF052E16),
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        maxLines = 1,
                        modifier = Modifier
                            .background(Color(0xFF4ADE80), RoundedCornerShape(8.dp))
                            .padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                }

                // Caliper overlay drawn directly at Left/Right/Top/Bottom border fractions
                val frontPath = uiState.frontCapture?.imagePath
                if (frontPath != null) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth(0.70f)
                            .aspectRatio(2.5f / 3.5f)
                            .align(Alignment.CenterHorizontally)
                            .clip(RoundedCornerShape(10.dp)),
                    ) {
                        AsyncImage(
                            model = frontPath,
                            contentDescription = "Front Card",
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.fillMaxSize(),
                        )
                        Canvas(modifier = Modifier.fillMaxSize()) {
                            val lx = leftBorderFrac * size.width
                            val rx = size.width - (rightBorderFrac * size.width)
                            val ty = topBorderFrac * size.height
                            val by = size.height - (bottomBorderFrac * size.height)

                            val lineColor = Color(0xFF38BDF8)
                            drawLine(lineColor, Offset(lx, 0f), Offset(lx, size.height), strokeWidth = 3.5f)
                            drawLine(lineColor, Offset(rx, 0f), Offset(rx, size.height), strokeWidth = 3.5f)
                            drawLine(lineColor, Offset(0f, ty), Offset(size.width, ty), strokeWidth = 3.5f)
                            drawLine(lineColor, Offset(0f, by), Offset(size.width, by), strokeWidth = 3.5f)
                        }
                    }
                    Text(
                        "Slide the 4 blue border lines onto the card's printed inner frame for exact centering:",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }

                // Grader Centering Ceilings
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    grade.centeringSummary.ceilings.forEach { (grader, ceiling) ->
                        Text(
                            "$grader: $ceiling",
                            style = MaterialTheme.typography.labelMedium,
                            modifier = Modifier
                                .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(6.dp))
                                .padding(horizontal = 8.dp, vertical = 4.dp),
                        )
                    }
                }

                // 4 Independent Visual Border Caliper Sliders (Left/Right -> L/R %, Top/Bottom -> T/B %)
                Text(
                    "Front L/R Centering: ${grade.centeringSummary.frontLr}",
                    fontWeight = FontWeight.SemiBold,
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Left Border (${"%.1f".format(leftBorderFrac * 100)}%)", style = MaterialTheme.typography.labelSmall)
                        Slider(
                            value = leftBorderFrac,
                            onValueChange = { v ->
                                leftBorderFrac = v
                                pushBorderCalipers(v, rightBorderFrac, topBorderFrac, bottomBorderFrac)
                            },
                            valueRange = 0.02f..0.28f,
                        )
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Right Border (${"%.1f".format(rightBorderFrac * 100)}%)", style = MaterialTheme.typography.labelSmall)
                        Slider(
                            value = rightBorderFrac,
                            onValueChange = { v ->
                                rightBorderFrac = v
                                pushBorderCalipers(leftBorderFrac, v, topBorderFrac, bottomBorderFrac)
                            },
                            valueRange = 0.02f..0.28f,
                        )
                    }
                }

                Text(
                    "Front T/B Centering: ${grade.centeringSummary.frontTb}",
                    fontWeight = FontWeight.SemiBold,
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Top Border (${"%.1f".format(topBorderFrac * 100)}%)", style = MaterialTheme.typography.labelSmall)
                        Slider(
                            value = topBorderFrac,
                            onValueChange = { v ->
                                topBorderFrac = v
                                pushBorderCalipers(leftBorderFrac, rightBorderFrac, v, bottomBorderFrac)
                            },
                            valueRange = 0.02f..0.28f,
                        )
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Bottom Border (${"%.1f".format(bottomBorderFrac * 100)}%)", style = MaterialTheme.typography.labelSmall)
                        Slider(
                            value = bottomBorderFrac,
                            onValueChange = { v ->
                                bottomBorderFrac = v
                                pushBorderCalipers(leftBorderFrac, rightBorderFrac, topBorderFrac, v)
                            },
                            valueRange = 0.02f..0.28f,
                        )
                    }
                }

                HorizontalDivider()

                // 2x2 Dedicated Macro Corner Loupe Grid (tap any corner for full-screen zoom + 1-tap Retake)
                val cornerPaths = uiState.bestCornerPathsInDisplayOrder
                val cornerSlots = listOf(
                    ScanSlot.CORNER_TL,
                    ScanSlot.CORNER_TR,
                    ScanSlot.CORNER_BL,
                    ScanSlot.CORNER_BR,
                )
                val cornerLabels = listOf("Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right")
                var zoomedCorner by remember { mutableStateOf<Triple<String, String, ScanSlot>?>(null) }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("4-Corner Macro Loupe", style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.Bold)
                        Text(
                            "Tap any corner to zoom or retake",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    OutlinedButton(
                        onClick = onAiInspectCorners,
                        enabled = !uiState.isBusy,
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        Text("AI Inspect", maxLines = 1, softWrap = false)
                    }
                }
                if (cornerPaths.any { it != null }) {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        listOf(listOf(0, 1), listOf(2, 3)).forEach { rowIndices ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                rowIndices.forEach { idx ->
                                    val path = cornerPaths.getOrNull(idx)
                                    Column(
                                        modifier = Modifier.weight(1f),
                                        horizontalAlignment = Alignment.CenterHorizontally,
                                        verticalArrangement = Arrangement.spacedBy(4.dp),
                                    ) {
                                        if (path != null) {
                                            AsyncImage(
                                                model = path,
                                                contentDescription = cornerLabels[idx],
                                                contentScale = ContentScale.Crop,
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .height(104.dp)
                                                    .clip(RoundedCornerShape(8.dp))
                                                    .clickable {
                                                        zoomedCorner = Triple(cornerLabels[idx], path, cornerSlots[idx])
                                                    },
                                            )
                                        } else {
                                            Box(
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .height(104.dp)
                                                    .clip(RoundedCornerShape(8.dp))
                                                    .background(MaterialTheme.colorScheme.surfaceVariant)
                                                    .clickable { onRetakeSlot(cornerSlots[idx]) },
                                                contentAlignment = Alignment.Center,
                                            ) {
                                                Text("Tap to Snap", style = MaterialTheme.typography.labelSmall)
                                            }
                                        }
                                        Text(cornerLabels[idx], style = MaterialTheme.typography.labelSmall)
                                    }
                                }
                            }
                        }
                    }
                }

                zoomedCorner?.let { (label, path, slot) ->
                    AlertDialog(
                        onDismissRequest = { zoomedCorner = null },
                        title = { Text("$label Corner Macro") },
                        text = {
                            AsyncImage(
                                model = path,
                                contentDescription = label,
                                contentScale = ContentScale.Fit,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(340.dp)
                                    .clip(RoundedCornerShape(10.dp)),
                            )
                        },
                        dismissButton = {
                            OutlinedButton(
                                onClick = {
                                    zoomedCorner = null
                                    onRetakeSlot(slot)
                                }
                            ) {
                                Icon(Icons.Default.CameraAlt, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text("Retake")
                            }
                        },
                        confirmButton = {
                            TextButton(onClick = { zoomedCorner = null }) {
                                Text("Close")
                            }
                        },
                    )
                }

                // AI Grader Audit Notes (surfaces real Gemini/Ximilar findings or fallback status)
                if (grade.notes.isNotEmpty()) {
                    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)) {
                        Column(
                            modifier = Modifier.padding(10.dp),
                            verticalArrangement = Arrangement.spacedBy(3.dp),
                        ) {
                            Text("Pre-Grade Audit Notes:", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold)
                            grade.notes.forEach { n ->
                                Text("• $n", style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }

                Text("Corners Score: ${"%.1f".format(defects.cornersScore)}")
                Slider(
                    value = defects.cornersScore.toFloat(),
                    onValueChange = { v -> onUpdateCenteringAndDefects(centering, defects.copy(cornersScore = v.toDouble())) },
                    valueRange = 5f..10f,
                    steps = 9,
                )

                Text("Edges Score: ${"%.1f".format(defects.edgesScore)}")
                Slider(
                    value = defects.edgesScore.toFloat(),
                    onValueChange = { v -> onUpdateCenteringAndDefects(centering, defects.copy(edgesScore = v.toDouble())) },
                    valueRange = 5f..10f,
                    steps = 9,
                )

                Text("Surface Score: ${"%.1f".format(defects.surfaceScore)}")
                Slider(
                    value = defects.surfaceScore.toFloat(),
                    onValueChange = { v -> onUpdateCenteringAndDefects(centering, defects.copy(surfaceScore = v.toDouble())) },
                    valueRange = 5f..10f,
                    steps = 9,
                )

                Text("Grade Probability Distribution:", style = MaterialTheme.typography.labelLarge)
                listOf("PSA_10", "PSA_9", "PSA_8", "PSA_7_OR_LESS").forEach { key ->
                    val prob = (grade.gradeProbabilities[key] ?: 0.0).toFloat()
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(key.replace('_', ' '), modifier = Modifier.width(108.dp), style = MaterialTheme.typography.bodySmall)
                        LinearProgressIndicator(
                            progress = { prob.coerceIn(0f, 1f) },
                            modifier = Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)),
                        )
                        Text("${"%.0f".format(prob * 100)}%", modifier = Modifier.width(38.dp), style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }

        // 4. Market Comps (Current & Past, Graded & Ungraded) + Free Deep Links
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        "Market Comps",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.weight(1f),
                    )
                    Spacer(Modifier.width(8.dp))
                    OutlinedButton(
                        onClick = onRefreshComps,
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        Icon(Icons.Default.Search, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("Fetch APIs", maxLines = 1, softWrap = false)
                    }
                }

                uiState.marketComps?.let { comps ->
                    if (comps.warnings.isNotEmpty()) {
                        comps.warnings.forEach { w ->
                            Text("• $w", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        comps.stats.rawActiveFloor?.let {
                            Text("Raw Active Floor: $${"%.2f".format(it)}", style = MaterialTheme.typography.bodySmall)
                        }
                        comps.stats.gradedActiveFloors["PSA_10"]?.let {
                            Text("PSA 10 Active Floor: $${"%.2f".format(it)}", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }

                Text("Sold Price Inputs (Auto-filled by APIs or enter from 130point / eBay Sold):", style = MaterialTheme.typography.labelMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = uiState.manualRawPrice,
                        onValueChange = { onUpdateManualPrices(it, uiState.manualPsa9Price, uiState.manualPsa10Price) },
                        label = { Text("Raw", maxLines = 1) },
                        prefix = { Text("$") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = uiState.manualPsa9Price,
                        onValueChange = { onUpdateManualPrices(uiState.manualRawPrice, it, uiState.manualPsa10Price) },
                        label = { Text("PSA 9", maxLines = 1) },
                        prefix = { Text("$") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = uiState.manualPsa10Price,
                        onValueChange = { onUpdateManualPrices(uiState.manualRawPrice, uiState.manualPsa9Price, it) },
                        label = { Text("PSA 10", maxLines = 1) },
                        prefix = { Text("$") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                }

                // Always-free $0 deep links split into Market Comps/Pop Reports & TCDB Checklists/Variations
                val effectiveLinks = remember(identity, uiState.marketComps?.deepLinks) {
                    val local = CenteringCalculator.buildFreeDeepLinks(identity)
                    val merged = LinkedHashMap(local)
                    uiState.marketComps?.deepLinks?.let { merged.putAll(it) }
                    if (identity.tcdbPid != null || identity.tcdbSid != null || identity.tcdbCid != null) {
                        merged.putAll(TcdbLinkHelper.buildTcdbDeepLinks(identity))
                    }
                    merged
                }

                var showLinkTcdbDialog by remember { mutableStateOf(false) }
                var tcdbUrlInput by remember { mutableStateOf("") }
                var tcdbUrlError by remember { mutableStateOf<String?>(null) }

                HorizontalDivider(modifier = Modifier.padding(vertical = 2.dp))
                Text(
                    "Market Comps & Pop Reports ($0/mo)",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    // 130point: copy clean space-separated query (no -PSA booleans) + open in Custom Tab
                    OutlinedButton(
                        onClick = {
                            val salesUrl = effectiveLinks["130point_sales"]
                                ?: effectiveLinks["130point_all"]
                                ?: TcdbLinkHelper.DEFAULT_130POINT_SALES_URL
                            TcdbLinkHelper.copyAndOpen130Point(context, identity, salesUrl)
                        },
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                    ) {
                        Icon(Icons.Default.ContentCopy, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("130point (Copy+Open)", maxLines = 1, softWrap = false)
                    }

                    val directCompButtons = listOf(
                        "ebay_sold_raw" to "eBay Sold (Raw)",
                        "ebay_sold_psa10" to "eBay Sold (PSA 10)",
                        "ebay_sold_psa9" to "eBay Sold (PSA 9)",
                    )
                    directCompButtons.forEach { (key, label) ->
                        val url = effectiveLinks[key]
                        if (!url.isNullOrBlank()) {
                            OutlinedButton(
                                onClick = { TcdbLinkHelper.openInCustomTab(context, url) },
                                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                            ) {
                                Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text(label, maxLines = 1, softWrap = false)
                            }
                        }
                    }

                    // GemRate Universal Pop Report (copy clean query + open Custom Tab)
                    val gemRateUrl = effectiveLinks["gemrate_pop"] ?: TcdbLinkHelper.DEFAULT_GEMRATE_URL
                    OutlinedButton(
                        onClick = { TcdbLinkHelper.copyAndOpenGemRate(context, identity, gemRateUrl) },
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                    ) {
                        Icon(Icons.Default.ContentCopy, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("GemRate Pop", maxLines = 1, softWrap = false)
                    }

                    val comcUrl = effectiveLinks["comc"] ?: effectiveLinks["comc_raw"]
                    if (!comcUrl.isNullOrBlank()) {
                        OutlinedButton(
                            onClick = { TcdbLinkHelper.openInCustomTab(context, comcUrl) },
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                        ) {
                            Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("COMC", maxLines = 1, softWrap = false)
                        }
                    }

                    val scpUrl = effectiveLinks["sportscardspro_web"]
                    if (!scpUrl.isNullOrBlank()) {
                        OutlinedButton(
                            onClick = { TcdbLinkHelper.openInCustomTab(context, scpUrl) },
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                        ) {
                            Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("SportsCardsPro", maxLines = 1, softWrap = false)
                        }
                    }
                }

                HorizontalDivider(modifier = Modifier.padding(vertical = 2.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        "TCDB Checklists & Variations ($0/mo)",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(
                        onClick = {
                            tcdbUrlError = null
                            showLinkTcdbDialog = true
                        },
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
                    ) {
                        Icon(Icons.Default.Link, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("Link TCDB URL", maxLines = 1, softWrap = false)
                    }
                }
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    val tcdbButtons = buildList {
                        if (identity.tcdbSid != null && identity.tcdbCid != null) {
                            add("tcdb_view_card" to "TCDB Card")
                            add("tcdb_card_price" to "TCDB Median $")
                        }
                        if (identity.tcdbPid != null) {
                            add("tcdb_player" to "TCDB Player")
                        } else if (identity.playerName.isNotBlank()) {
                            add("tcdb_player" to "TCDB Player Search")
                        }
                        add("tcdb_checklist" to if (identity.tcdbSid != null) "TCDB Checklist" else "TCDB Search")
                        if (identity.tcdbSid == null) {
                            add("tcdb_set_search" to "Set Search")
                        }
                        add("tcdb_year_sets" to (identity.year?.let { "Year Sets ($it)" } ?: "Year Sets"))
                        if (identity.tcdbSid != null) {
                            add("tcdb_parallels" to "Parallels")
                            add("tcdb_errors" to "Errors")
                        }
                        add("tcdb_image_search" to "Image Search")
                    }
                    tcdbButtons.forEach { (key, label) ->
                        val url = effectiveLinks[key]
                        if (!url.isNullOrBlank()) {
                            OutlinedButton(
                                onClick = { TcdbLinkHelper.openInCustomTab(context, url) },
                                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                            ) {
                                Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text(label, maxLines = 1, softWrap = false)
                            }
                        }
                    }
                }

                if (showLinkTcdbDialog) {
                    AlertDialog(
                        onDismissRequest = { showLinkTcdbDialog = false },
                        title = { Text("Link TCDB URL") },
                        text = {
                            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(
                                    "Paste a tcdb.com card, checklist, inserts, or player URL to lock sid/cid/pid into your Vault (zero scraping — parsed offline).",
                                    style = MaterialTheme.typography.bodySmall,
                                )
                                OutlinedTextField(
                                    value = tcdbUrlInput,
                                    onValueChange = {
                                        tcdbUrlInput = it
                                        tcdbUrlError = null
                                    },
                                    label = { Text("https://www.tcdb.com/...") },
                                    modifier = Modifier.fillMaxWidth(),
                                    singleLine = false,
                                    maxLines = 3,
                                    isError = tcdbUrlError != null,
                                )
                                if (tcdbUrlError != null) {
                                    Text(
                                        text = tcdbUrlError!!,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.error,
                                    )
                                }
                                OutlinedButton(
                                    onClick = {
                                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                                        val clipText = clipboard?.primaryClip?.getItemAt(0)?.coerceToText(context)?.toString().orEmpty()
                                        if (clipText.isNotBlank()) {
                                            tcdbUrlInput = clipText.trim()
                                            tcdbUrlError = null
                                        }
                                    },
                                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
                                ) {
                                    Icon(Icons.Default.ContentCopy, contentDescription = null, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(4.dp))
                                    Text("Paste from Clipboard")
                                }
                            }
                        },
                        dismissButton = {
                            TextButton(onClick = { showLinkTcdbDialog = false }) {
                                Text("Cancel")
                            }
                        },
                        confirmButton = {
                            Button(
                                onClick = {
                                    val parsed = TcdbLinkHelper.parseTcdbUrl(tcdbUrlInput)
                                    if (parsed == null) {
                                        tcdbUrlError = "Could not extract TCDB sid, cid, or pid from that URL."
                                    } else {
                                        val applied = onLinkTcdbUrl?.invoke(tcdbUrlInput) ?: run {
                                            onUpdateIdentity { cur ->
                                                cur.copy(
                                                    tcdbPid = parsed.pid ?: cur.tcdbPid,
                                                    tcdbSid = parsed.sid ?: cur.tcdbSid,
                                                    tcdbCid = parsed.cid ?: cur.tcdbCid,
                                                )
                                            }
                                            true
                                        }
                                        if (applied) {
                                            val parts = listOfNotNull(
                                                parsed.pid?.let { "pid=$it" },
                                                parsed.sid?.let { "sid=$it" },
                                                parsed.cid?.let { "cid=$it" },
                                            ).joinToString(", ")
                                            Toast.makeText(
                                                context,
                                                "Linked TCDB ($parts) — tap Save to persist",
                                                Toast.LENGTH_SHORT,
                                            ).show()
                                            tcdbUrlInput = ""
                                            showLinkTcdbDialog = false
                                        }
                                    }
                                }
                            ) {
                                Text("Link")
                            }
                        },
                    )
                }
            }
        }

        if (uiState.feeSettings.betaTesterMode) {
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.45f)),
            ) {
                Column(
                    modifier = Modifier.padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        "5-Second Beta Tester Feedback",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                    )
                    Text(
                        "Tester: ${uiState.feeSettings.testerId.ifBlank { "jason" }} • Logs ID diffs, crop quality, slab ground truth & EV check.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )

                    Text("Crop Quality", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        listOf(
                            "CLEAN" to "Crop Clean",
                            "CUT_OFF" to "Cut Off",
                            "EXTRA_MAT" to "Extra Mat",
                        ).forEach { (code, label) ->
                            FilterChip(
                                selected = uiState.betaCropStatus == code,
                                onClick = { onSetBetaCropStatus(code) },
                                label = { Text(label) },
                            )
                        }
                    }

                    Text("Actual Slab Grade (If Graded)", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        listOf(
                            "RAW" to "Raw (Ungraded)",
                            "PSA 10" to "PSA 10",
                            "PSA 9" to "PSA 9",
                            "PSA 8" to "PSA 8",
                            "PSA <=7" to "PSA <=7",
                            "SGC 10" to "SGC 10",
                            "BGS 9.5" to "BGS 9.5",
                            "TAG 10" to "TAG 10",
                        ).forEach { (code, label) ->
                            FilterChip(
                                selected = uiState.betaKnownSlabGrade == code,
                                onClick = { onSetBetaKnownSlabGrade(code) },
                                label = { Text(label) },
                            )
                        }
                    }

                    Text("Visible Defect Tags", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        listOf(
                            "CLEAN_CORNERS" to "Clean Corners",
                            "WHITENING" to "Whitening",
                            "SOFT_DINGED" to "Soft/Dinged",
                            "EDGE_CHIP" to "Edge Chip",
                            "PRINT_LINE_SCRATCH" to "Print Line/Scratch",
                            "OFF_CENTER" to "Off-Center",
                        ).forEach { (code, label) ->
                            FilterChip(
                                selected = code in uiState.betaDefectTags,
                                onClick = { onToggleBetaDefectTag(code) },
                                label = { Text(label) },
                            )
                        }
                    }

                    Text("EV Verdict Check", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        listOf(
                            "AGREE" to "Agree",
                            "TOO_HIGH" to "Too High",
                            "TOO_LOW" to "Too Low",
                        ).forEach { (code, label) ->
                            FilterChip(
                                selected = uiState.betaVerdictAgreement == code,
                                onClick = { onSetBetaVerdictAgreement(code) },
                                label = { Text(label) },
                            )
                        }
                    }

                    if (uiState.queuedBetaCount > 0) {
                        Text(
                            "Offline queue: ${uiState.queuedBetaCount} beta sample(s) waiting to sync",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.primary,
                            fontWeight = FontWeight.SemiBold,
                        )
                    }

                    Button(
                        onClick = onSaveToVaultAndSendBeta,
                        enabled = !uiState.isBusy,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(Icons.Default.Save, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Save to Vault & Send Beta Sample")
                    }
                }
            }
        }

        OutlinedTextField(
            value = uiState.cardNotes,
            onValueChange = onUpdateNotes,
            label = { Text("Collector Notes (print lines, surface observations, target buy/sell)") },
            modifier = Modifier.fillMaxWidth(),
            minLines = 2,
        )
    }
}
