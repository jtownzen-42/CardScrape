package com.cardscrape.app.ui.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.cardscrape.app.data.model.TokenUpdateRequest
import com.cardscrape.app.data.model.UserFeeSettings
import com.cardscrape.app.ui.CardScrapeUiState

@Composable
fun SettingsScreen(
    uiState: CardScrapeUiState,
    onSaveFeeSettings: (UserFeeSettings) -> Unit,
    onTestConnection: () -> Unit,
    onSaveByokTokens: (TokenUpdateRequest) -> Unit,
    onSyncQueuedBeta: () -> Unit = {},
) {
    val cur = uiState.feeSettings
    var backendUrl by remember(cur.backendUrl) { mutableStateOf(cur.backendUrl) }
    var testerId by remember(cur.testerId) { mutableStateOf(cur.testerId) }
    var betaTesterMode by remember(cur.betaTesterMode) { mutableStateOf(cur.betaTesterMode) }
    var uploadBetaPhotos by remember(cur.uploadBetaPhotos) { mutableStateOf(cur.uploadBetaPhotos) }
    var betaAdminPin by remember(cur.betaAdminPin) { mutableStateOf(cur.betaAdminPin) }
    var psaFee by remember(cur.psaValueFee) { mutableStateOf(cur.psaValueFee.toString()) }
    var sgcFee by remember(cur.sgcStandardFee) { mutableStateOf(cur.sgcStandardFee.toString()) }
    var cgcFee by remember(cur.cgcEconomyFee) { mutableStateOf(cur.cgcEconomyFee.toString()) }
    var bgsFee by remember(cur.bgsStandardFee) { mutableStateOf(cur.bgsStandardFee.toString()) }
    var tagFee by remember(cur.tagStandardFee) { mutableStateOf(cur.tagStandardFee.toString()) }
    var shipTotal by remember(cur.shippingTotal) { mutableStateOf(cur.shippingTotal.toString()) }
    var batchSize by remember(cur.batchSize) { mutableStateOf(cur.batchSize.toString()) }
    var pcHold by remember(cur.personalCollectionHold) { mutableStateOf(cur.personalCollectionHold) }

    // Optional BYOK token input fields (sent straight to local backend; never persisted in APK)
    var localVlmUrl by remember { mutableStateOf("") }
    var geminiKey by remember { mutableStateOf("") }
    var cardSightKey by remember { mutableStateOf("") }
    var ximilarKey by remember { mutableStateOf("") }
    var sportscardsProToken by remember { mutableStateOf("") }
    var ebayClientId by remember { mutableStateOf("") }
    var ebayClientSecret by remember { mutableStateOf("") }
    var psaToken by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Settings & BYOK Providers", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)

        // 1. Backend Connection
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Companion Backend", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(
                    "Default USB URL is http://127.0.0.1:8088 (with adb reverse tcp:8088 tcp:8088). Over Wi-Fi use http://<PC_LAN_IP>:8088; on Emulator use http://10.0.2.2:8088.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = backendUrl,
                    onValueChange = { backendUrl = it },
                    label = { Text("Backend Base URL") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = {
                        onSaveFeeSettings(cur.copy(backendUrl = backendUrl))
                        onTestConnection()
                    }) {
                        Text("Save URL & Test Connection")
                    }
                }
                uiState.backendConnectionStatus?.let {
                    Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
                }
            }
        }

        // 1b. Beta Tester & Buddy Mode
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Beta Tester & Buddy Mode", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(
                    "Tag scans with your Tester ID and send 5-second ground-truth feedback (offline-queued when away from Wi-Fi).",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = testerId,
                    onValueChange = { testerId = it },
                    label = { Text("Tester ID") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Beta Tester Mode (5-Sec Feedback Card)", fontWeight = FontWeight.SemiBold)
                        Text("Show quick ground-truth chips on Card Detail", style = MaterialTheme.typography.bodySmall)
                    }
                    Spacer(Modifier.width(8.dp))
                    Switch(checked = betaTesterMode, onCheckedChange = { betaTesterMode = it })
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Include 6-Shot Photos in Beta Upload (Trains YOLO26)", fontWeight = FontWeight.SemiBold)
                        Text("Uploads front, back & 4 corner macros with your feedback", style = MaterialTheme.typography.bodySmall)
                    }
                    Spacer(Modifier.width(8.dp))
                    Switch(checked = uploadBetaPhotos, onCheckedChange = { uploadBetaPhotos = it })
                }
                TokenField("Host Admin PIN (Optional — for pushing BYOK tokens)", betaAdminPin) {
                    betaAdminPin = it
                }
                Button(
                    onClick = {
                        onSaveFeeSettings(
                            cur.copy(
                                testerId = testerId.trim().ifBlank { "jason" },
                                betaTesterMode = betaTesterMode,
                                uploadBetaPhotos = uploadBetaPhotos,
                                betaAdminPin = betaAdminPin.trim(),
                            )
                        )
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Save Beta Settings")
                }
                OutlinedButton(
                    onClick = onSyncQueuedBeta,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Sync Queued Beta Samples (${uiState.queuedBetaCount})")
                }
            }
        }

        // 2. Provider Statuses
        if (uiState.providerStatuses.isNotEmpty()) {
            Card(
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Active Provider Matrix", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    uiState.providerStatuses.forEach { p ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(p.label, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                                Text(
                                    "${p.costTier}${p.maskedPreview?.let { " • $it" } ?: ""}",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            val statusColor = when (p.status) {
                                "active_free", "active_token" -> MaterialTheme.colorScheme.primary
                                else -> MaterialTheme.colorScheme.onSurfaceVariant
                            }
                            Text(
                                text = when (p.status) {
                                    "active_free" -> "FREE ON"
                                    "active_token" -> "TOKEN ON"
                                    else -> "NOT SET"
                                },
                                color = statusColor,
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.Bold,
                            )
                        }
                    }
                }
            }
        }

        // 3. Drop-In BYOK Tokens
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Drop-In BYOK API Tokens (Optional)", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(
                    "Leave blank for $0/mo mode. Only non-blank fields you fill below will be sent to your backend.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = localVlmUrl,
                    onValueChange = { localVlmUrl = it },
                    label = { Text("Local VLM Base URL (e.g. http://127.0.0.1:11434)") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )
                TokenField("Gemini API Key (Free tier / Vision JSON)", geminiKey) { geminiKey = it }
                TokenField("CardSight AI Key (Free ~750/mo)", cardSightKey) { cardSightKey = it }
                TokenField("PSA Public API Bearer Token", psaToken) { psaToken = it }
                TokenField("SportsCardsPro / PriceCharting Token", sportscardsProToken) { sportscardsProToken = it }
                TokenField("Ximilar API Key", ximilarKey) { ximilarKey = it }
                TokenField("eBay Client ID", ebayClientId) { ebayClientId = it }
                TokenField("eBay Client Secret", ebayClientSecret) { ebayClientSecret = it }

                Button(
                    onClick = {
                        onSaveByokTokens(
                            TokenUpdateRequest(
                                localVlmBaseUrl = localVlmUrl.takeIf { it.isNotBlank() },
                                geminiApiKey = geminiKey.takeIf { it.isNotBlank() },
                                cardsightApiKey = cardSightKey.takeIf { it.isNotBlank() },
                                psaApiToken = psaToken.takeIf { it.isNotBlank() },
                                sportscardsproApiToken = sportscardsProToken.takeIf { it.isNotBlank() },
                                ximilarApiKey = ximilarKey.takeIf { it.isNotBlank() },
                                ebayClientId = ebayClientId.takeIf { it.isNotBlank() },
                                ebayClientSecret = ebayClientSecret.takeIf { it.isNotBlank() },
                            )
                        )
                        geminiKey = ""
                        cardSightKey = ""
                        psaToken = ""
                        sportscardsProToken = ""
                        ximilarKey = ""
                        ebayClientId = ""
                        ebayClientSecret = ""
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Push Entered Tokens to Backend")
                }
            }
        }

        // 4. Editable Grader Fees & EV Parameters
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Grading Fees & EV Assumptions", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FeeField("PSA Value $", psaFee, Modifier.weight(1f)) { psaFee = it }
                    FeeField("SGC Std $", sgcFee, Modifier.weight(1f)) { sgcFee = it }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FeeField("CGC Econ $", cgcFee, Modifier.weight(1f)) { cgcFee = it }
                    FeeField("BGS Std $", bgsFee, Modifier.weight(1f)) { bgsFee = it }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FeeField("TAG Value $ (No Upcharge)", tagFee, Modifier.weight(1f)) { tagFee = it }
                    FeeField("Round-Trip Ship $", shipTotal, Modifier.weight(1f)) { shipTotal = it }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FeeField("Batch Size", batchSize, Modifier.weight(1f)) { batchSize = it }
                    Spacer(Modifier.weight(1f))
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Personal Collection Hold (0% Selling Fee)", fontWeight = FontWeight.SemiBold)
                        Text("Turn off to subtract ~13.25% + $0.40/order marketplace fees", style = MaterialTheme.typography.bodySmall)
                    }
                    Spacer(Modifier.width(8.dp))
                    Switch(checked = pcHold, onCheckedChange = { pcHold = it })
                }
                Button(
                    onClick = {
                        onSaveFeeSettings(
                            cur.copy(
                                backendUrl = backendUrl,
                                psaValueFee = psaFee.toDoubleOrNull() ?: cur.psaValueFee,
                                sgcStandardFee = sgcFee.toDoubleOrNull() ?: cur.sgcStandardFee,
                                cgcEconomyFee = cgcFee.toDoubleOrNull() ?: cur.cgcEconomyFee,
                                bgsStandardFee = bgsFee.toDoubleOrNull() ?: cur.bgsStandardFee,
                                tagStandardFee = tagFee.toDoubleOrNull() ?: cur.tagStandardFee,
                                shippingTotal = shipTotal.toDoubleOrNull() ?: cur.shippingTotal,
                                batchSize = batchSize.toIntOrNull()?.coerceAtLeast(1) ?: cur.batchSize,
                                personalCollectionHold = pcHold,
                            )
                        )
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Save Fee Settings")
                }
            }
        }
    }
}

@Composable
private fun TokenField(label: String, value: String, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        visualTransformation = PasswordVisualTransformation(),
        modifier = Modifier.fillMaxWidth(),
        singleLine = true,
    )
}

@Composable
private fun FeeField(label: String, value: String, modifier: Modifier, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        modifier = modifier,
        singleLine = true,
    )
}
