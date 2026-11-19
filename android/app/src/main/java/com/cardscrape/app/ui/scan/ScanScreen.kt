package com.cardscrape.app.ui.scan

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.UseCaseGroup
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.FlashOff
import androidx.compose.material.icons.filled.FlashOn
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import coil.compose.AsyncImage
import com.cardscrape.app.ui.CardScrapeUiState
import com.cardscrape.app.ui.ScanSlot
import com.cardscrape.app.vision.CardGeometryProcessor
import com.cardscrape.app.vision.NormalizedGuideRect
import kotlinx.coroutines.delay
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.sqrt

@Composable
fun ScanScreen(
    uiState: CardScrapeUiState,
    onSelectSlot: (ScanSlot) -> Unit,
    onSelectZoomRatio: (Float) -> Unit,
    onBitmapCaptured: (Bitmap, NormalizedGuideRect?) -> Unit,
    onUriPicked: (android.net.Uri) -> Unit,
    onAnalyzeClick: () -> Unit,
    onResetClick: () -> Unit,
) {
    val context = LocalContext.current
    var hasCameraPermission by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) ==
                PackageManager.PERMISSION_GRANTED
        )
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted -> hasCameraPermission = granted }

    val galleryLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.PickVisualMedia()
    ) { uri -> if (uri != null) onUriPicked(uri) }

    // 2D Accelerometer Bubble Level (Roll X & Pitch Y in degrees)
    var tiltRollDeg by remember { mutableFloatStateOf(0f) }
    var tiltPitchDeg by remember { mutableFloatStateOf(0f) }
    var totalTiltDeg by remember { mutableFloatStateOf(0f) }

    DisposableEffect(context) {
        val sensorManager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val accel = sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val listener = object : SensorEventListener {
            override fun onSensorChanged(event: SensorEvent) {
                val x = event.values[0]
                val y = event.values[1]
                val z = event.values[2]
                val norm = sqrt(x * x + y * y + z * z).coerceAtLeast(0.01f)
                if (norm > 1f) {
                    val roll = Math.toDegrees(atan2(x.toDouble(), abs(z).toDouble())).toFloat()
                    val pitch = Math.toDegrees(atan2(y.toDouble(), abs(z).toDouble())).toFloat()
                    val total = Math.toDegrees(atan2(sqrt(x * x + y * y).toDouble(), abs(z).toDouble())).toFloat()
                    // Low-pass smooth for steady bullseye
                    tiltRollDeg = tiltRollDeg * 0.7f + roll * 0.3f
                    tiltPitchDeg = tiltPitchDeg * 0.7f + pitch * 0.3f
                    totalTiltDeg = totalTiltDeg * 0.7f + total * 0.3f
                }
            }
            override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
        }
        if (accel != null) {
            sensorManager.registerListener(listener, accel, SensorManager.SENSOR_DELAY_UI)
        }
        onDispose { sensorManager.unregisterListener(listener) }
    }

    // CameraX controls state
    var cameraRef by remember { mutableStateOf<Camera?>(null) }
    var imageCapture by remember { mutableStateOf<ImageCapture?>(null) }
    var previewViewRef by remember { mutableStateOf<PreviewView?>(null) }
    var previewBoxSize by remember { mutableStateOf(IntSize.Zero) }

    var minZoom by remember { mutableFloatStateOf(1.0f) }
    var maxZoom by remember { mutableFloatStateOf(5.0f) }
    var torchEnabled by remember { mutableStateOf(false) }
    var showResetConfirm by remember { mutableStateOf(false) }

    var evMin by remember { mutableIntStateOf(-4) }
    var evMax by remember { mutableIntStateOf(4) }
    var evIndex by remember { mutableIntStateOf(0) }

    // Live quality telemetry from ImageAnalysis
    var liveSharpness by remember { mutableDoubleStateOf(0.0) }
    var liveGlareRatio by remember { mutableDoubleStateOf(0.0) }
    var tapFocusPoint by remember { mutableStateOf<Offset?>(null) }

    LaunchedEffect(tapFocusPoint) {
        if (tapFocusPoint != null) {
            delay(1400)
            tapFocusPoint = null
        }
    }

    // Read lens capabilities once on bind and keep the user's selected zoom locked across ALL shots
    LaunchedEffect(cameraRef, uiState.selectedZoomRatio) {
        val cam = cameraRef ?: return@LaunchedEffect
        val zState = cam.cameraInfo.zoomState.value
        val minZ = zState?.minZoomRatio ?: 1.0f
        val maxZ = zState?.maxZoomRatio ?: 5.0f
        minZoom = minZ
        maxZoom = maxZ
        val target = uiState.selectedZoomRatio.coerceIn(minZ, maxZ)
        cam.cameraControl.setZoomRatio(target)

        val expState = cam.cameraInfo.exposureState
        if (expState.isExposureCompensationSupported) {
            evMin = expState.exposureCompensationRange.lower
            evMax = expState.exposureCompensationRange.upper
        }
    }

    val isLevelOk = if (uiState.activeSlot == ScanSlot.RAKING) {
        totalTiltDeg in 10f..25f
    } else {
        totalTiltDeg <= 4.5f
    }
    val isSharpOk = liveSharpness >= 180.0
    val hasGlareWarning = liveGlareRatio > 0.08
    val isAlignedReady = isLevelOk && isSharpOk && !hasGlareWarning

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 10.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        // Top Guided Step Header
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = uiState.activeSlot.promptTitle,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    text = uiState.activeSlot.promptHint,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                )
            }
            Spacer(Modifier.width(6.dp))
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    text = "${uiState.requiredCompletedCount}/6",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold,
                    color = if (uiState.allRequiredCaptured) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.tertiary,
                    modifier = Modifier
                        .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(8.dp))
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                )
                val capturedAny = ScanSlot.entries.any { uiState.captureFor(it) != null }
                if (capturedAny) {
                    IconButton(
                        onClick = { showResetConfirm = true },
                        modifier = Modifier.size(34.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "Reset Scan",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(20.dp),
                        )
                    }
                }
            }
        }

        if (showResetConfirm) {
            val totalCaptured = ScanSlot.entries.count { uiState.captureFor(it) != null }
            AlertDialog(
                onDismissRequest = { showResetConfirm = false },
                title = { Text("Reset Current Scan?") },
                text = { Text("This will clear all $totalCaptured captured photo(s) and start fresh.") },
                dismissButton = {
                    TextButton(onClick = { showResetConfirm = false }) {
                        Text("Cancel")
                    }
                },
                confirmButton = {
                    Button(
                        onClick = {
                            showResetConfirm = false
                            onResetClick()
                        }
                    ) {
                        Text("Clear All")
                    }
                },
            )
        }

        // Main Pro Camera Viewfinder
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .clip(RoundedCornerShape(16.dp))
                .background(Color.Black)
                .onSizeChanged { previewBoxSize = it }
                .pointerInput(cameraRef, previewViewRef) {
                    detectTapGestures { offset ->
                        val cam = cameraRef ?: return@detectTapGestures
                        val pv = previewViewRef ?: return@detectTapGestures
                        tapFocusPoint = offset
                        val pt = pv.meteringPointFactory.createPoint(offset.x, offset.y)
                        val action = FocusMeteringAction.Builder(
                            pt,
                            FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE,
                        ).setAutoCancelDuration(3, TimeUnit.SECONDS).build()
                        cam.cameraControl.startFocusAndMetering(action)
                    }
                },
            contentAlignment = Alignment.Center,
        ) {
            if (hasCameraPermission) {
                ProCameraPreviewBox(
                    modifier = Modifier.fillMaxSize(),
                    onCameraBound = { cam, cap, pv ->
                        cameraRef = cam
                        imageCapture = cap
                        previewViewRef = pv
                    },
                    onFrameTelemetry = { sharpness, glare ->
                        liveSharpness = sharpness
                        liveGlareRatio = glare
                    },
                )
            } else {
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.padding(24.dp),
                ) {
                    Text("Camera permission needed for live scanning (or use Gallery import).")
                    Button(onClick = { permissionLauncher.launch(Manifest.permission.CAMERA) }) {
                        Text("Grant Camera Permission")
                    }
                }
            }

            // Context-Aware Precision Reticle + Dimmed Scrim + 2D Bullseye Level + Mini-Map
            AimingReticleOverlay(
                slot = uiState.activeSlot,
                isAlignedReady = isAlignedReady,
                isLevelOk = isLevelOk,
                tiltRollDeg = tiltRollDeg,
                tiltPitchDeg = tiltPitchDeg,
                tapFocusPoint = tapFocusPoint,
            )

            // Top-Left Live Readiness Badges (LEVEL / SHARP / GLARE)
            Row(
                modifier = Modifier
                    .align(Alignment.TopStart)
                    .padding(10.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                StatusPill(
                    text = if (uiState.activeSlot == ScanSlot.RAKING) {
                        "TILT ${"%.0f".format(totalTiltDeg)}°"
                    } else if (isLevelOk) {
                        "LEVEL ✓"
                    } else {
                        "TILT ${"%.0f".format(totalTiltDeg)}°"
                    },
                    isGood = isLevelOk,
                )
                StatusPill(
                    text = if (isSharpOk) "SHARP ✓" else "FOCUS...",
                    isGood = isSharpOk,
                )
                if (hasGlareWarning) {
                    StatusPill(text = "GLARE! LOWER EV", isGood = false)
                }
            }

            // Top-Right Mini Card Diagram showing exactly what zone/corner is targeted
            CardMiniMapBadge(
                slot = uiState.activeSlot,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(10.dp),
            )

            // Bottom-Inside Viewfinder Pro Controls: Pixel 11 Pro Optical Zoom Pills + Torch
            Row(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(horizontal = 10.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .background(Color(0x99000000), RoundedCornerShape(20.dp))
                        .padding(horizontal = 6.dp, vertical = 3.dp),
                ) {
                    val presets = buildList {
                        if (minZoom <= 0.8f) add(0.7f to "Macro")
                        add(1.0f to "1×")
                        if (maxZoom >= 2.0f) add(2.0f to "2×")
                        if (maxZoom >= 3.0f) add(3.0f to "3×")
                        if (maxZoom >= 5.0f) add(5.0f to "5×")
                    }
                    presets.forEach { (ratio, label) ->
                        val selected = abs(uiState.selectedZoomRatio - ratio) < 0.25f
                        Text(
                            text = label,
                            fontSize = 11.sp,
                            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
                            color = if (selected) Color.Black else Color.White,
                            modifier = Modifier
                                .clip(RoundedCornerShape(14.dp))
                                .background(if (selected) Color(0xFF4ADE80) else Color.Transparent)
                                .clickable {
                                    val clamped = ratio.coerceIn(minZoom, maxZoom)
                                    onSelectZoomRatio(clamped)
                                    cameraRef?.cameraControl?.setZoomRatio(clamped)
                                }
                                .padding(horizontal = 8.dp, vertical = 4.dp),
                        )
                    }
                }

                // Continuous LED Torch Toggle (great for exposing corner whitening / edges)
                IconButton(
                    onClick = {
                        torchEnabled = !torchEnabled
                        cameraRef?.cameraControl?.enableTorch(torchEnabled)
                    },
                    modifier = Modifier
                        .size(36.dp)
                        .background(
                            if (torchEnabled) Color(0xFFFBBF24) else Color(0x99000000),
                            CircleShape,
                        ),
                ) {
                    Icon(
                        imageVector = if (torchEnabled) Icons.Default.FlashOn else Icons.Default.FlashOff,
                        contentDescription = "Toggle Light",
                        tint = if (torchEnabled) Color.Black else Color.White,
                        modifier = Modifier.size(18.dp),
                    )
                }
            }

            if (uiState.isBusy) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(Color(0xAA000000)),
                    contentAlignment = Alignment.Center,
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        CircularProgressIndicator()
                        Spacer(Modifier.height(8.dp))
                        Text(uiState.statusMessage ?: "Processing...")
                    }
                }
            }
        }

        // Compact Anti-Glare Exposure Compensation Slider (critical for Chrome / Prizm cards)
        if (evMax > evMin) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    "EV ${if (evIndex > 0) "+$evIndex" else "$evIndex"}",
                    style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier.width(46.dp),
                )
                Slider(
                    value = evIndex.toFloat(),
                    onValueChange = { v ->
                        val idx = v.toInt().coerceIn(evMin, evMax)
                        evIndex = idx
                        cameraRef?.cameraControl?.setExposureCompensationIndex(idx)
                    },
                    valueRange = evMin.coerceAtLeast(-6).toFloat()..evMax.coerceAtMost(6).toFloat(),
                    modifier = Modifier.weight(1f).height(26.dp),
                )
                Text(
                    "Anti-Glare",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        // 6-Shot Required (+1 Optional Surface) Interactive Filmstrip
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            ScanSlot.entries.forEach { slot ->
                val cap = uiState.captureFor(slot)
                val isSelected = uiState.activeSlot == slot
                SlotFilmstripThumb(
                    label = slot.shortLabel,
                    imagePath = cap?.imagePath,
                    isSelected = isSelected,
                    isRequired = slot.isRequired,
                    onClick = { onSelectSlot(slot) },
                )
            }
        }

        // Status Feedback
        uiState.statusMessage?.let { msg ->
            Text(
                text = msg,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
                maxLines = 1,
            )
        }

        // Primary Shutter + Gallery Row
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OutlinedButton(
                onClick = {
                    galleryLauncher.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                },
                modifier = Modifier.weight(0.75f),
            ) {
                Icon(Icons.Default.PhotoLibrary, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Gallery", fontSize = 12.sp)
            }

            Button(
                enabled = hasCameraPermission && imageCapture != null && !uiState.isBusy,
                onClick = {
                    val cap = imageCapture ?: return@Button
                    val guideRect = computeNormalizedGuideRect(
                        uiState.activeSlot,
                        previewBoxSize.width.toFloat(),
                        previewBoxSize.height.toFloat(),
                    )
                    val executor = ContextCompat.getMainExecutor(context)
                    cap.takePicture(
                        executor,
                        object : ImageCapture.OnImageCapturedCallback() {
                            override fun onCaptureSuccess(image: ImageProxy) {
                                val bmp = imageProxyToBitmap(image)
                                image.close()
                                if (bmp != null) onBitmapCaptured(bmp, guideRect)
                            }
                            override fun onError(exception: ImageCaptureException) = Unit
                        },
                    )
                },
                modifier = Modifier.weight(1.45f),
            ) {
                Icon(Icons.Default.CameraAlt, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(6.dp))
                Text(
                    text = "Snap ${uiState.activeSlot.shortLabel}",
                    fontWeight = FontWeight.Bold,
                )
            }
        }

        // Full-width Analyze Button (Reset moved safely to top-right header with confirmation)
        Button(
            enabled = uiState.allRequiredCaptured && !uiState.isBusy,
            onClick = onAnalyzeClick,
            modifier = Modifier.fillMaxWidth(),
        ) {
            val label = if (uiState.allRequiredCaptured) {
                "Analyze Card & 4 Corners (6/6 ✓)"
            } else {
                "Need ${6 - uiState.requiredCompletedCount} more shot(s) (${uiState.requiredCompletedCount}/6)"
            }
            Text(label, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        }
    }
}

private fun computeGuidePixelRect(slot: ScanSlot, w: Float, h: Float): Rect {
    if (w <= 0f || h <= 0f) return Rect(0f, 0f, 1f, 1f)
    return if (slot.isCorner) {
        // Comfortable centered square corner macro zone (~54% of shorter dimension)
        val side = minOf(w, h) * 0.56f
        val left = (w - side) / 2f
        val top = (h - side) / 2f
        Rect(left, top, left + side, top + side)
    } else {
        // Exact 2.5 : 3.5 card ratio sized comfortably (~64% height) so phone stays ~12-16" away
        val targetH = h * 0.64f
        var finalW = targetH * (2.5f / 3.5f)
        var finalH = targetH
        val maxW = w * 0.76f
        if (finalW > maxW) {
            finalW = maxW
            finalH = finalW * (3.5f / 2.5f)
        }
        val left = (w - finalW) / 2f
        val top = (h - finalH) / 2f
        Rect(left, top, left + finalW, top + finalH)
    }
}

private fun computeNormalizedGuideRect(slot: ScanSlot, w: Float, h: Float): NormalizedGuideRect? {
    if (w <= 1f || h <= 1f) return null
    val r = computeGuidePixelRect(slot, w, h)
    return NormalizedGuideRect(
        left = (r.left / w).coerceIn(0f, 1f),
        top = (r.top / h).coerceIn(0f, 1f),
        right = (r.right / w).coerceIn(0f, 1f),
        bottom = (r.bottom / h).coerceIn(0f, 1f),
    )
}

@Composable
private fun AimingReticleOverlay(
    slot: ScanSlot,
    isAlignedReady: Boolean,
    isLevelOk: Boolean,
    tiltRollDeg: Float,
    tiltPitchDeg: Float,
    tapFocusPoint: Offset?,
) {
    Canvas(modifier = Modifier.fillMaxSize()) {
        val rect = computeGuidePixelRect(slot, size.width, size.height)
        val frameColor = when {
            isAlignedReady -> Color(0xFF4ADE80) // Crisp Green when level + sharp + low glare
            isLevelOk -> Color(0xFF38BDF8)      // Sky blue when level
            else -> Color(0xFFFBBF24)           // Amber when tilted
        }

        // Dim exterior outside target window so card framing pops immediately
        val cutout = Path().apply {
            addRoundRect(
                androidx.compose.ui.geometry.RoundRect(
                    rect = rect,
                    cornerRadius = CornerRadius(18f, 18f),
                )
            )
        }
        clipPath(cutout, clipOp = ClipOp.Difference) {
            drawRect(Color(0x88000000))
        }

        if (!slot.isCorner) {
            // Full card border + bright corner L-brackets + subtle 50/50 centering ticks
            drawRoundRect(
                color = frameColor.copy(alpha = 0.65f),
                topLeft = Offset(rect.left, rect.top),
                size = Size(rect.width, rect.height),
                cornerRadius = CornerRadius(18f, 18f),
                style = Stroke(width = 3f),
            )
            val tick = 34f
            val stroke = 7f
            // TL
            drawLine(frameColor, Offset(rect.left, rect.top), Offset(rect.left + tick, rect.top), stroke, StrokeCap.Round)
            drawLine(frameColor, Offset(rect.left, rect.top), Offset(rect.left, rect.top + tick), stroke, StrokeCap.Round)
            // TR
            drawLine(frameColor, Offset(rect.right, rect.top), Offset(rect.right - tick, rect.top), stroke, StrokeCap.Round)
            drawLine(frameColor, Offset(rect.right, rect.top), Offset(rect.right, rect.top + tick), stroke, StrokeCap.Round)
            // BL
            drawLine(frameColor, Offset(rect.left, rect.bottom), Offset(rect.left + tick, rect.bottom), stroke, StrokeCap.Round)
            drawLine(frameColor, Offset(rect.left, rect.bottom), Offset(rect.left, rect.bottom - tick), stroke, StrokeCap.Round)
            // BR
            drawLine(frameColor, Offset(rect.right, rect.bottom), Offset(rect.right - tick, rect.bottom), stroke, StrokeCap.Round)
            drawLine(frameColor, Offset(rect.right, rect.bottom), Offset(rect.right, rect.bottom - tick), stroke, StrokeCap.Round)

            // Center 50/50 edge alignment notches
            val midX = rect.center.x
            val midY = rect.center.y
            drawLine(frameColor.copy(alpha = 0.5f), Offset(midX, rect.top), Offset(midX, rect.top + 14f), 2.5f)
            drawLine(frameColor.copy(alpha = 0.5f), Offset(midX, rect.bottom - 14f), Offset(midX, rect.bottom), 2.5f)
            drawLine(frameColor.copy(alpha = 0.5f), Offset(rect.left, midY), Offset(rect.left + 14f, midY), 2.5f)
            drawLine(frameColor.copy(alpha = 0.5f), Offset(rect.right - 14f, midY), Offset(rect.right, midY), 2.5f)
        } else {
            // Dedicated Corner Macro Box + Bold Directional Corner L-Angle Guide
            drawRoundRect(
                color = frameColor.copy(alpha = 0.45f),
                topLeft = Offset(rect.left, rect.top),
                size = Size(rect.width, rect.height),
                cornerRadius = CornerRadius(18f, 18f),
                style = Stroke(width = 3f),
            )
            val pad = rect.width * 0.22f
            val arm = rect.width * 0.52f
            val cornerStroke = 9f
            when (slot) {
                ScanSlot.CORNER_TL -> {
                    val tip = Offset(rect.left + pad, rect.top + pad)
                    drawLine(frameColor, tip, Offset(tip.x + arm, tip.y), cornerStroke, StrokeCap.Round)
                    drawLine(frameColor, tip, Offset(tip.x, tip.y + arm), cornerStroke, StrokeCap.Round)
                    drawCircle(frameColor, radius = 8f, center = tip)
                }
                ScanSlot.CORNER_TR -> {
                    val tip = Offset(rect.right - pad, rect.top + pad)
                    drawLine(frameColor, tip, Offset(tip.x - arm, tip.y), cornerStroke, StrokeCap.Round)
                    drawLine(frameColor, tip, Offset(tip.x, tip.y + arm), cornerStroke, StrokeCap.Round)
                    drawCircle(frameColor, radius = 8f, center = tip)
                }
                ScanSlot.CORNER_BL -> {
                    val tip = Offset(rect.left + pad, rect.bottom - pad)
                    drawLine(frameColor, tip, Offset(tip.x + arm, tip.y), cornerStroke, StrokeCap.Round)
                    drawLine(frameColor, tip, Offset(tip.x, tip.y - arm), cornerStroke, StrokeCap.Round)
                    drawCircle(frameColor, radius = 8f, center = tip)
                }
                ScanSlot.CORNER_BR -> {
                    val tip = Offset(rect.right - pad, rect.bottom - pad)
                    drawLine(frameColor, tip, Offset(tip.x - arm, tip.y), cornerStroke, StrokeCap.Round)
                    drawLine(frameColor, tip, Offset(tip.x, tip.y - arm), cornerStroke, StrokeCap.Round)
                    drawCircle(frameColor, radius = 8f, center = tip)
                }
                else -> Unit
            }
        }

        // Center 2D Bullseye Bubble Level (tells you instantly when phone is dead flat)
        if (slot != ScanSlot.RAKING) {
            val center = rect.center
            drawCircle(
                color = Color.White.copy(alpha = 0.55f),
                radius = 22f,
                center = center,
                style = Stroke(width = 2.5f),
            )
            val dx = (tiltRollDeg.coerceIn(-15f, 15f) / 15f) * 32f
            val dy = (tiltPitchDeg.coerceIn(-15f, 15f) / 15f) * 32f
            drawCircle(
                color = if (isLevelOk) Color(0xFF4ADE80) else Color(0xFFFBBF24),
                radius = 9f,
                center = Offset(center.x - dx, center.y + dy),
            )
        }

        // Tap-to-focus visual ring
        tapFocusPoint?.let { pt ->
            drawCircle(
                color = Color(0xFFFBBF24),
                radius = 44f,
                center = pt,
                style = Stroke(width = 3.5f),
            )
        }
    }
}

@Composable
private fun StatusPill(text: String, isGood: Boolean) {
    Text(
        text = text,
        fontSize = 11.sp,
        fontWeight = FontWeight.Bold,
        color = if (isGood) Color(0xFF052E16) else Color(0xFF451A03),
        modifier = Modifier
            .background(
                if (isGood) Color(0xDD4ADE80) else Color(0xDDFBBF24),
                RoundedCornerShape(8.dp),
            )
            .padding(horizontal = 7.dp, vertical = 3.dp),
    )
}

@Composable
private fun CardMiniMapBadge(slot: ScanSlot, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .background(Color(0xAA000000), RoundedCornerShape(8.dp))
            .padding(6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Canvas(modifier = Modifier.size(28.dp, 38.dp)) {
            drawRoundRect(
                color = Color.White.copy(alpha = 0.6f),
                cornerRadius = CornerRadius(4f, 4f),
                style = Stroke(width = 2.5f),
            )
            val hi = Color(0xFF4ADE80)
            when (slot) {
                ScanSlot.FRONT, ScanSlot.BACK, ScanSlot.RAKING -> {
                    drawRoundRect(
                        color = hi.copy(alpha = 0.35f),
                        cornerRadius = CornerRadius(4f, 4f),
                    )
                }
                ScanSlot.CORNER_TL -> drawCircle(hi, radius = 7f, center = Offset(4f, 4f))
                ScanSlot.CORNER_TR -> drawCircle(hi, radius = 7f, center = Offset(size.width - 4f, 4f))
                ScanSlot.CORNER_BL -> drawCircle(hi, radius = 7f, center = Offset(4f, size.height - 4f))
                ScanSlot.CORNER_BR -> drawCircle(hi, radius = 7f, center = Offset(size.width - 4f, size.height - 4f))
            }
        }
        Text(slot.shortLabel, fontSize = 9.sp, color = Color.White, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun SlotFilmstripThumb(
    label: String,
    imagePath: String?,
    isSelected: Boolean,
    isRequired: Boolean,
    onClick: () -> Unit,
) {
    val borderColor = when {
        isSelected -> MaterialTheme.colorScheme.primary
        imagePath != null -> Color(0xFF22C55E)
        else -> MaterialTheme.colorScheme.surfaceVariant
    }
    Column(
        modifier = Modifier
            .width(56.dp)
            .clip(RoundedCornerShape(10.dp))
            .border(if (isSelected) 2.dp else 1.dp, borderColor, RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(3.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp)
                .clip(RoundedCornerShape(6.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            if (imagePath != null) {
                AsyncImage(
                    model = imagePath,
                    contentDescription = label,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
                Icon(
                    imageVector = Icons.Default.CheckCircle,
                    contentDescription = null,
                    tint = Color(0xFF4ADE80),
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(2.dp)
                        .size(14.dp),
                )
            } else {
                Text(
                    if (isRequired) "+" else "opt",
                    fontSize = 11.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        Text(
            text = label,
            fontSize = 10.sp,
            fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
            color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
        )
    }
}

@Composable
private fun ProCameraPreviewBox(
    modifier: Modifier = Modifier,
    onCameraBound: (Camera, ImageCapture, PreviewView) -> Unit,
    onFrameTelemetry: (Double, Double) -> Unit,
) {
    val lifecycleOwner = LocalLifecycleOwner.current
    val analysisExecutor = remember { Executors.newSingleThreadExecutor() }

    DisposableEffect(Unit) {
        onDispose { analysisExecutor.shutdown() }
    }

    AndroidView(
        modifier = modifier,
        factory = { ctx ->
            val previewView = PreviewView(ctx).apply {
                scaleType = PreviewView.ScaleType.FILL_CENTER
                implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            }
            previewView.post {
                val future = ProcessCameraProvider.getInstance(ctx)
                future.addListener({
                    val provider = future.get()
                    val highResSelector = ResolutionSelector.Builder()
                        .setResolutionStrategy(ResolutionStrategy.HIGHEST_AVAILABLE_STRATEGY)
                        .build()

                    val preview = Preview.Builder()
                        .setResolutionSelector(highResSelector)
                        .build()
                        .also { it.surfaceProvider = previewView.surfaceProvider }

                    val capture = ImageCapture.Builder()
                        .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
                        .setJpegQuality(98)
                        .setResolutionSelector(highResSelector)
                        .build()

                    var lastAnalysisMs = 0L
                    val analysis = ImageAnalysis.Builder()
                        .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                        .build()
                        .apply {
                            setAnalyzer(analysisExecutor) { proxy ->
                                val now = System.currentTimeMillis()
                                if (now - lastAnalysisMs >= 250L) {
                                    lastAnalysisMs = now
                                    val yPlane = proxy.planes.firstOrNull()
                                    if (yPlane != null) {
                                        val buf = yPlane.buffer
                                        val bytes = ByteArray(buf.remaining())
                                        buf.get(bytes)
                                        val sharp = CardGeometryProcessor.estimateLumaSharpness(
                                            bytes,
                                            proxy.width,
                                            proxy.height,
                                            yPlane.rowStride,
                                        )
                                        var clipped = 0
                                        var sampled = 0
                                        var i = 0
                                        while (i < bytes.size) {
                                            if ((bytes[i].toInt() and 0xFF) >= 246) clipped++
                                            sampled++
                                            i += 16
                                        }
                                        val glare = if (sampled > 0) clipped.toDouble() / sampled else 0.0
                                        previewView.post { onFrameTelemetry(sharp, glare) }
                                    }
                                }
                                proxy.close()
                            }
                        }

                    runCatching {
                        provider.unbindAll()
                        val viewPort = previewView.viewPort
                        val camera = if (viewPort != null) {
                            val group = UseCaseGroup.Builder()
                                .setViewPort(viewPort)
                                .addUseCase(preview)
                                .addUseCase(capture)
                                .addUseCase(analysis)
                                .build()
                            provider.bindToLifecycle(
                                lifecycleOwner,
                                CameraSelector.DEFAULT_BACK_CAMERA,
                                group,
                            )
                        } else {
                            provider.bindToLifecycle(
                                lifecycleOwner,
                                CameraSelector.DEFAULT_BACK_CAMERA,
                                preview,
                                capture,
                                analysis,
                            )
                        }
                        onCameraBound(camera, capture, previewView)
                    }
                }, ContextCompat.getMainExecutor(ctx))
            }
            previewView
        },
    )
}

private fun imageProxyToBitmap(image: ImageProxy): Bitmap? {
    val buffer = image.planes.firstOrNull()?.buffer ?: return null
    val bytes = ByteArray(buffer.remaining())
    buffer.get(bytes)
    val raw = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
    // CameraX ViewPort cropRect is in unrotated sensor coordinates; crop BEFORE rotating
    val crop = image.cropRect
    val cropped = if (
        crop.width() > 0 && crop.height() > 0 &&
        crop.left >= 0 && crop.top >= 0 &&
        crop.right <= raw.width && crop.bottom <= raw.height &&
        (crop.width() < raw.width || crop.height() < raw.height)
    ) {
        Bitmap.createBitmap(raw, crop.left, crop.top, crop.width(), crop.height())
    } else {
        raw
    }
    val rotation = image.imageInfo.rotationDegrees
    if (rotation == 0) return cropped
    val matrix = Matrix().apply { postRotate(rotation.toFloat()) }
    return Bitmap.createBitmap(cropped, 0, 0, cropped.width, cropped.height, matrix, true)
}
