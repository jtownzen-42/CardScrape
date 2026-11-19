package com.cardscrape.app.ui

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.Inventory2
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.cardscrape.app.ui.detail.CardDetailScreen
import com.cardscrape.app.ui.scan.ScanScreen
import com.cardscrape.app.ui.settings.SettingsScreen
import com.cardscrape.app.ui.vault.VaultScreen

private enum class TopRoute(val route: String, val label: String) {
    SCAN("scan", "Scan"),
    VAULT("vault", "Vault"),
    SETTINGS("settings", "Settings"),
}

@Composable
fun CardScrapeApp(viewModel: CardScrapeViewModel = viewModel()) {
    val navController = rememberNavController()
    val uiState by viewModel.uiState.collectAsState()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentDest = backStackEntry?.destination
    val showBottomBar = currentDest?.route != "detail"

    Scaffold(
        bottomBar = {
            if (showBottomBar) {
                NavigationBar {
                    TopRoute.entries.forEach { tab ->
                        val icon = when (tab) {
                            TopRoute.SCAN -> Icons.Default.CameraAlt
                            TopRoute.VAULT -> Icons.Default.Inventory2
                            TopRoute.SETTINGS -> Icons.Default.Settings
                        }
                        NavigationBarItem(
                            selected = currentDest?.hierarchy?.any { it.route == tab.route } == true,
                            onClick = {
                                navController.navigate(tab.route) {
                                    popUpTo(TopRoute.SCAN.route) { saveState = true }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            icon = { Icon(icon, contentDescription = tab.label) },
                            label = { Text(tab.label) },
                        )
                    }
                }
            }
        }
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = TopRoute.SCAN.route,
            modifier = Modifier.padding(innerPadding),
        ) {
            composable(TopRoute.SCAN.route) {
                ScanScreen(
                    uiState = uiState,
                    onSelectSlot = viewModel::selectScanSlot,
                    onSelectZoomRatio = viewModel::setSelectedZoomRatio,
                    onBitmapCaptured = { bmp, guideRect ->
                        viewModel.processBitmapForActiveSlot(bmp, guideRect)
                    },
                    onUriPicked = viewModel::processUriForActiveSlot,
                    onAnalyzeClick = {
                        viewModel.analyzeCurrentScan {
                            navController.navigate("detail")
                        }
                    },
                    onResetClick = viewModel::clearCurrentScan,
                )
            }
            composable(TopRoute.VAULT.route) {
                VaultScreen(
                    uiState = uiState,
                    onSelectSportFilter = viewModel::setVaultSportFilter,
                    onOpenCard = { record ->
                        viewModel.openVaultCard(record) {
                            navController.navigate("detail")
                        }
                    },
                    onDeleteCard = viewModel::deleteVaultCard,
                    onBuildExportCsv = viewModel::buildVaultCsv,
                )
            }
            composable(TopRoute.SETTINGS.route) {
                SettingsScreen(
                    uiState = uiState,
                    onSaveFeeSettings = viewModel::updateFeeSettings,
                    onTestConnection = viewModel::testBackendConnection,
                    onSaveByokTokens = viewModel::saveByokTokens,
                    onSyncQueuedBeta = viewModel::syncQueuedBetaSamples,
                )
            }
            composable("detail") {
                CardDetailScreen(
                    uiState = uiState,
                    onBack = { navController.popBackStack() },
                    onUpdateIdentity = viewModel::updateIdentity,
                    onUpdateCenteringAndDefects = { c, d -> viewModel.updateCenteringAndDefects(c, d) },
                    onAiInspectCorners = viewModel::runAiCornerInspection,
                    onRetakeSlot = { slot ->
                        viewModel.selectScanSlot(slot)
                        navController.popBackStack()
                    },
                    onRefreshComps = viewModel::fetchMarketComps,
                    onUpdateManualPrices = viewModel::updateManualPrices,
                    onUpdateNotes = viewModel::updateNotes,
                    onSaveToVault = viewModel::saveCurrentToVault,
                    onSetBetaCropStatus = viewModel::setBetaCropStatus,
                    onSetBetaKnownSlabGrade = viewModel::setBetaKnownSlabGrade,
                    onToggleBetaDefectTag = viewModel::toggleBetaDefectTag,
                    onSetBetaVerdictAgreement = viewModel::setBetaVerdictAgreement,
                    onSaveToVaultAndSendBeta = viewModel::saveToVaultAndSendBetaSample,
                )
            }
        }
    }
}
