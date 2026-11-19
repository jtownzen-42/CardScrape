package com.cardscrape.app.ui.vault

import android.content.Intent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.cardscrape.app.data.model.Sport
import com.cardscrape.app.data.model.VaultCardRecord
import com.cardscrape.app.ui.CardScrapeUiState

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VaultScreen(
    uiState: CardScrapeUiState,
    onSelectSportFilter: (Sport?) -> Unit,
    onOpenCard: (VaultCardRecord) -> Unit,
    onDeleteCard: (Long) -> Unit,
    onBuildExportCsv: () -> String,
) {
    val context = LocalContext.current
    val filtered = if (uiState.vaultSportFilter == null) {
        uiState.vaultCards
    } else {
        uiState.vaultCards.filter { it.identity.sport == uiState.vaultSportFilter }
    }

    val totalRaw = filtered.sumOf { it.rawValueUsd ?: 0.0 }
    val totalPsa10 = filtered.sumOf { it.psa10ValueUsd ?: 0.0 }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Personal Card Vault", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            OutlinedButton(
                enabled = uiState.vaultCards.isNotEmpty(),
                onClick = {
                    val csv = onBuildExportCsv()
                    val shareIntent = Intent(Intent.ACTION_SEND).apply {
                        type = "text/csv"
                        putExtra(Intent.EXTRA_SUBJECT, "CardScrape Vault Export")
                        putExtra(Intent.EXTRA_TEXT, csv)
                    }
                    context.startActivity(Intent.createChooser(shareIntent, "Export Vault CSV"))
                },
            ) {
                Icon(Icons.Default.Share, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Export CSV")
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(12.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column {
                    Text("${filtered.size} Cards Saved", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text("Offline SQLite Collection", style = MaterialTheme.typography.bodySmall)
                }
                Column(horizontalAlignment = Alignment.End) {
                    Text("Raw Total: $${"%.2f".format(totalRaw)}", style = MaterialTheme.typography.bodyMedium)
                    Text("PSA 10 Upside: $${"%.2f".format(totalPsa10)}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
                }
            }
        }

        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(
                selected = uiState.vaultSportFilter == null,
                onClick = { onSelectSportFilter(null) },
                label = { Text("All") },
            )
            listOf(Sport.BASEBALL, Sport.BASKETBALL, Sport.FOOTBALL, Sport.HOCKEY).forEach { sp ->
                FilterChip(
                    selected = uiState.vaultSportFilter == sp,
                    onClick = { onSelectSportFilter(sp) },
                    label = { Text(sp.name) },
                )
            }
        }

        if (filtered.isEmpty()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 48.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text("No saved cards yet.", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(4.dp))
                Text(
                    "Scan a card in the Scan tab and tap Save to build your vault.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(filtered, key = { it.id }) { card ->
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onOpenCard(card) },
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            if (card.frontImagePath != null) {
                                AsyncImage(
                                    model = card.frontImagePath,
                                    contentDescription = card.identity.playerName,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier
                                        .size(56.dp, 76.dp)
                                        .clip(RoundedCornerShape(6.dp)),
                                )
                                Spacer(Modifier.width(10.dp))
                            }
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    card.identity.playerName.ifBlank { "Unnamed Card" },
                                    fontWeight = FontWeight.Bold,
                                )
                                Text(
                                    listOfNotNull(
                                        card.identity.year?.toString(),
                                        card.identity.maker.takeIf { it.isNotBlank() },
                                        card.identity.setName.takeIf { it.isNotBlank() },
                                        card.identity.cardNumber.takeIf { it.isNotBlank() }?.let { "#$it" },
                                    ).joinToString(" "),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                                Text(
                                    "Proj PSA ${card.projectedPsaGrade} • ${card.verdict.replace('_', ' ')}",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                                card.rawValueUsd?.let { raw ->
                                    val adv = card.gradingAdvantageUsd?.let { " • EV ${"%+.2f".format(it)}" } ?: ""
                                    Text("Raw $${"%.2f".format(raw)}$adv", style = MaterialTheme.typography.bodySmall)
                                }
                            }
                            IconButton(onClick = { onDeleteCard(card.id) }) {
                                Icon(Icons.Default.Delete, contentDescription = "Delete")
                            }
                        }
                    }
                }
            }
        }
    }
}
