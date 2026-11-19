package com.cardscrape.app.ui.detail

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.TextButton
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
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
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
import coil.compose.AsyncImage
import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.ui.CardScrapeUiState

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CardDetailScreen(
    uiState: CardScrapeUiState,
    onBack: () -> Unit,
    onUpdateIdentity: ((CardIdentity) -> CardIdentity) -> Unit,
    onUpdateCenteringAndDefects: (CenteringInput, DefectInputs) -> Unit,
    onAiInspectCorners: () -> Unit,
    onRefreshComps: () -> Unit,
    onUpdateManualPrices: (String, String, String) -> Unit,
    onUpdateNotes: (String) -> Unit,
    onSaveToVault: () -> Unit,
) {
    val context = LocalContext.current
    val identity = uiState.identity
    val centering = uiState.centering
    val defects = uiState.defects
    val grade = uiState.gradeEstimate
    val roi = uiState.roiResponse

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
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                }
                Text("Card Evaluation & EV", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            }
            Button(onClick = onSaveToVault) {
                Icon(Icons.Default.Save, contentDescription = null)
                Spacer(Modifier.width(6.dp))
                Text("Save")
            }
        }

        // Warnings banner (e.g. $0 offline mode notice)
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
                Text("Card Identity (${identity.sourceProvider})", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)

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
                    label = { Text("Set / Brand (e.g. Prizm, Topps Chrome, Young Guns)") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )

                Text("Parallel / Variation (1-Tap Disambiguation):", style = MaterialTheme.typography.labelMedium)
                val allParallels = (identity.parallelCandidates + listOf("Base", "Silver Prizm", "Refractor", "Holo")).distinct()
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
            }
        }

        // 3. Interactive Centering Calipers & Grade Estimation
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("Pre-Grade Estimate", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text(
                        "${grade.projectedLabel} • ${grade.confidence} CONF",
                        color = MaterialTheme.colorScheme.primary,
                        fontWeight = FontWeight.Bold,
                    )
                }

                // Caliper overlay on captured front image
                val frontPath = uiState.frontCapture?.imagePath
                if (frontPath != null) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth(0.65f)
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
                            val leftMargin = ((centering.frontLeftPct / 100f) * 0.16f).toFloat() * size.width
                            val rightMargin = (((100f - centering.frontLeftPct) / 100f) * 0.16f).toFloat() * size.width
                            val topMargin = ((centering.frontTopPct / 100f) * 0.14f).toFloat() * size.height
                            val bottomMargin = (((100f - centering.frontTopPct) / 100f) * 0.14f).toFloat() * size.height

                            val lineColor = Color(0xFF38BDF8)
                            drawLine(lineColor, Offset(leftMargin, 0f), Offset(leftMargin, size.height), strokeWidth = 3f)
                            drawLine(lineColor, Offset(size.width - rightMargin, 0f), Offset(size.width - rightMargin, size.height), strokeWidth = 3f)
                            drawLine(lineColor, Offset(0f, topMargin), Offset(size.width, topMargin), strokeWidth = 3f)
                            drawLine(lineColor, Offset(0f, size.height - bottomMargin), Offset(size.width, size.height - bottomMargin), strokeWidth = 3f)
                        }
                    }
                }

                // Grader Centering Ceilings
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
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

                Text("Front L/R Centering: ${grade.centeringSummary.frontLr}")
                Slider(
                    value = centering.frontLeftPct.toFloat(),
                    onValueChange = { v -> onUpdateCenteringAndDefects(centering.copy(frontLeftPct = v.toDouble()), defects) },
                    valueRange = 25f..75f,
                )

                Text("Front T/B Centering: ${grade.centeringSummary.frontTb}")
                Slider(
                    value = centering.frontTopPct.toFloat(),
                    onValueChange = { v -> onUpdateCenteringAndDefects(centering.copy(frontTopPct = v.toDouble()), defects) },
                    valueRange = 25f..75f,
                )

                // 2x2 Dedicated Macro Corner Loupe Grid (tap any corner for full-screen zoom) + AI Inspect
                val cornerPaths = uiState.bestCornerPathsInDisplayOrder
                var zoomedCorner by remember { mutableStateOf<Pair<String, String>?>(null) }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("4-Corner Macro Loupe", style = MaterialTheme.typography.labelLarge)
                        Text(
                            "Tap any corner photo for close-up inspection",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    OutlinedButton(onClick = onAiInspectCorners, enabled = !uiState.isBusy) {
                        Text("AI Inspect")
                    }
                }
                if (cornerPaths.any { it != null }) {
                    val labels = listOf("Top-Left", "Top-Right", "Bottom-Left", "Bottom-Right")
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(listOf(0, 1), listOf(2, 3)).forEach { rowIndices ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                rowIndices.forEach { idx ->
                                    val path = cornerPaths.getOrNull(idx)
                                    Column(
                                        modifier = Modifier.weight(1f),
                                        horizontalAlignment = Alignment.CenterHorizontally,
                                    ) {
                                        if (path != null) {
                                            AsyncImage(
                                                model = path,
                                                contentDescription = labels[idx],
                                                contentScale = ContentScale.Crop,
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .height(104.dp)
                                                    .clip(RoundedCornerShape(8.dp))
                                                    .clickable { zoomedCorner = labels[idx] to path },
                                            )
                                        } else {
                                            Box(
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .height(104.dp)
                                                    .clip(RoundedCornerShape(8.dp))
                                                    .background(MaterialTheme.colorScheme.surfaceVariant),
                                                contentAlignment = Alignment.Center,
                                            ) {
                                                Text("No shot", style = MaterialTheme.typography.labelSmall)
                                            }
                                        }
                                        Text(labels[idx], style = MaterialTheme.typography.labelSmall)
                                    }
                                }
                            }
                        }
                    }
                }

                zoomedCorner?.let { (label, path) ->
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
                        confirmButton = {
                            TextButton(onClick = { zoomedCorner = null }) {
                                Text("Close")
                            }
                        },
                    )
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
                    Text("Market Comps (Raw vs Graded)", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    OutlinedButton(onClick = onRefreshComps) {
                        Icon(Icons.Default.Search, contentDescription = null)
                        Spacer(Modifier.width(4.dp))
                        Text("Fetch APIs")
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
                        label = { Text("Raw $") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = uiState.manualPsa9Price,
                        onValueChange = { onUpdateManualPrices(uiState.manualRawPrice, it, uiState.manualPsa10Price) },
                        label = { Text("PSA 9 $") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = uiState.manualPsa10Price,
                        onValueChange = { onUpdateManualPrices(uiState.manualRawPrice, uiState.manualPsa9Price, it) },
                        label = { Text("PSA 10 $") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                }

                // Always-free $0 deep links to 130point and eBay Sold
                val links = uiState.marketComps?.deepLinks ?: emptyMap()
                if (links.isNotEmpty()) {
                    Text("Free Instant Comp Lookups ($0/mo):", style = MaterialTheme.typography.labelMedium)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        val buttonSpecs = listOf(
                            "130point_all" to "130point Sold",
                            "ebay_sold_raw" to "eBay Sold (Raw)",
                            "ebay_sold_psa10" to "eBay Sold (PSA 10)",
                            "ebay_sold_psa9" to "eBay Sold (PSA 9)",
                        )
                        buttonSpecs.forEach { (key, label) ->
                            val url = links[key]
                            if (!url.isNullOrBlank()) {
                                OutlinedButton(
                                    onClick = {
                                        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                                        context.startActivity(intent)
                                    }
                                ) {
                                    Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null)
                                    Spacer(Modifier.width(4.dp))
                                    Text(label)
                                }
                            }
                        }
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
