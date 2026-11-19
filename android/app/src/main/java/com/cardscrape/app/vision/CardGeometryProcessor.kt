package com.cardscrape.app.vision

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import org.opencv.android.OpenCVLoader
import org.opencv.android.Utils
import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfDouble
import org.opencv.core.MatOfPoint
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import java.io.File
import java.io.FileOutputStream
import kotlin.math.hypot
import kotlin.math.round

data class NormalizedGuideRect(
    val left: Float,
    val top: Float,
    val right: Float,
    val bottom: Float,
)

data class ProcessedCardImage(
    val flattenedBitmap: Bitmap,
    val savedFilePath: String,
    val cornerCropPaths: List<String>,
    val sharpnessScore: Double,
    val glareRatio: Double,
    val perspectiveWarped: Boolean,
    val estimatedLeftPct: Double = 50.0,
    val estimatedTopPct: Double = 50.0,
)

object CardGeometryProcessor {
    @Volatile
    private var opencvInitialized = false

    fun ensureOpenCv(): Boolean {
        if (opencvInitialized) return true
        opencvInitialized = runCatching { OpenCVLoader.initLocal() }.getOrDefault(false)
        return opencvInitialized
    }

    fun loadBitmapFromUri(context: Context, uri: Uri, maxDim: Int = 2200): Bitmap? {
        val raw = context.contentResolver.openInputStream(uri)?.use { stream ->
            BitmapFactory.decodeStream(stream)
        } ?: return null
        return scaleDownIfNeeded(raw, maxDim)
    }

    fun scaleDownIfNeeded(bitmap: Bitmap, maxDim: Int = 2200): Bitmap {
        val largest = maxOf(bitmap.width, bitmap.height)
        if (largest <= maxDim) return bitmap
        val scale = maxDim.toFloat() / largest.toFloat()
        val w = (bitmap.width * scale).toInt().coerceAtLeast(1)
        val h = (bitmap.height * scale).toInt().coerceAtLeast(1)
        return Bitmap.createScaledBitmap(bitmap, w, h, true)
    }

    /**
     * Crop a Bitmap to the normalized viewfinder guide box (with an optional extra margin
     * so OpenCV contour detection still sees the full outer border of the card).
     */
    fun cropToGuideRect(
        bitmap: Bitmap,
        guide: NormalizedGuideRect?,
        extraMarginFraction: Float = 0.0f,
    ): Bitmap {
        if (guide == null) return bitmap
        val w = bitmap.width.toFloat()
        val h = bitmap.height.toFloat()
        val boxW = (guide.right - guide.left) * w
        val boxH = (guide.bottom - guide.top) * h
        val padX = boxW * extraMarginFraction
        val padY = boxH * extraMarginFraction

        val x0 = (guide.left * w - padX).toInt().coerceIn(0, bitmap.width - 1)
        val y0 = (guide.top * h - padY).toInt().coerceIn(0, bitmap.height - 1)
        val x1 = (guide.right * w + padX).toInt().coerceIn(x0 + 1, bitmap.width)
        val y1 = (guide.bottom * h + padY).toInt().coerceIn(y0 + 1, bitmap.height)
        return Bitmap.createBitmap(bitmap, x0, y0, x1 - x0, y1 - y0)
    }

    /**
     * Process a dedicated close-up corner macro photo: crop cleanly to the corner reticle
     * region without full-card quad distortion, and measure sharpness + glare.
     */
    fun processCornerMacroBitmap(
        context: Context,
        inputBitmap: Bitmap,
        slotTag: String,
        guideRect: NormalizedGuideRect? = null,
    ): ProcessedCardImage {
        val cardsDir = File(context.filesDir, "scans").apply { mkdirs() }
        val ts = System.currentTimeMillis()
        val outFile = File(cardsDir, "${slotTag}_${ts}.jpg")

        val cropped = cropToGuideRect(inputBitmap, guideRect, extraMarginFraction = 0.04f)
        val finalBmp = scaleDownIfNeeded(cropped, maxDim = 1200)

        var sharpness = 100.0
        var glare = 0.0
        if (ensureOpenCv()) {
            val mat = Mat()
            val gray = Mat()
            Utils.bitmapToMat(finalBmp, mat)
            Imgproc.cvtColor(mat, gray, Imgproc.COLOR_RGBA2GRAY)
            sharpness = computeLaplacianVariance(gray)
            glare = computeGlareRatio(gray)
            mat.release()
            gray.release()
        }

        saveJpeg(finalBmp, outFile, quality = 95)
        return ProcessedCardImage(
            flattenedBitmap = finalBmp,
            savedFilePath = outFile.absolutePath,
            cornerCropPaths = listOf(outFile.absolutePath),
            sharpnessScore = sharpness,
            glareRatio = glare,
            perspectiveWarped = false,
            estimatedLeftPct = 50.0,
            estimatedTopPct = 50.0,
        )
    }

    /**
     * Detect card 4-corner quad using OpenCV inside the guided ROI, apply perspective warp
     * into standard 2.5 : 3.5 card proportions (750 x 1050), estimate initial centering,
     * extract 4 corner crops, and measure Laplacian sharpness + glare ratio.
     */
    fun processCardBitmap(
        context: Context,
        inputBitmap: Bitmap,
        slotTag: String,
        guideRect: NormalizedGuideRect? = null,
    ): ProcessedCardImage {
        val cardsDir = File(context.filesDir, "scans").apply { mkdirs() }
        val ts = System.currentTimeMillis()
        val mainFile = File(cardsDir, "${slotTag}_${ts}.jpg")

        // First crop around the viewfinder guide box (+12% margin) so desk clutter is ignored
        val roiBitmap = cropToGuideRect(inputBitmap, guideRect, extraMarginFraction = 0.12f)
        // Exact guide-box fallback if background contrast is low and contour detection misses
        val tightGuideBitmap = cropToGuideRect(inputBitmap, guideRect, extraMarginFraction = 0.0f)

        if (!ensureOpenCv()) {
            saveJpeg(tightGuideBitmap, mainFile)
            val crops = sliceCornerCrops(tightGuideBitmap, cardsDir, "${slotTag}_${ts}")
            return ProcessedCardImage(
                flattenedBitmap = tightGuideBitmap,
                savedFilePath = mainFile.absolutePath,
                cornerCropPaths = crops,
                sharpnessScore = 100.0,
                glareRatio = 0.0,
                perspectiveWarped = false,
            )
        }

        val srcMat = Mat()
        Utils.bitmapToMat(roiBitmap, srcMat)
        val bgr = Mat()
        Imgproc.cvtColor(srcMat, bgr, Imgproc.COLOR_RGBA2BGR)
        val gray = Mat()
        Imgproc.cvtColor(bgr, gray, Imgproc.COLOR_BGR2GRAY)

        val sharpness = computeLaplacianVariance(gray)
        val glareRatio = computeGlareRatio(gray)

        val corners = detectCardCorners(bgr, gray)
        var warpedBitmap = tightGuideBitmap
        var warped = false

        if (corners != null) {
            val targetW = 750.0
            val targetH = 1050.0
            val srcPts = MatOfPoint2f(*corners.toTypedArray())
            val dstPts = MatOfPoint2f(
                Point(0.0, 0.0),
                Point(targetW - 1.0, 0.0),
                Point(targetW - 1.0, targetH - 1.0),
                Point(0.0, targetH - 1.0),
            )
            val matrix = Imgproc.getPerspectiveTransform(srcPts, dstPts)
            val dstMat = Mat(targetH.toInt(), targetW.toInt(), srcMat.type())
            Imgproc.warpPerspective(srcMat, dstMat, matrix, Size(targetW, targetH))
            warpedBitmap = Bitmap.createBitmap(targetW.toInt(), targetH.toInt(), Bitmap.Config.ARGB_8888)
            Utils.matToBitmap(dstMat, warpedBitmap)
            warped = true
            srcPts.release()
            dstPts.release()
            matrix.release()
            dstMat.release()
        }

        srcMat.release()
        bgr.release()
        gray.release()

        val (estLeftPct, estTopPct) = estimateCenteringPct(warpedBitmap)

        saveJpeg(warpedBitmap, mainFile)
        // Extract automatic fallback corner crops from the FULL-RESOLUTION ROI bitmap
        // (mapping detected quad corners when perspective-warped) instead of downscaled 750x1050.
        val cornerCrops = sliceCornerCrops(
            bitmap = if (corners != null) roiBitmap else tightGuideBitmap,
            dir = cardsDir,
            prefix = "${slotTag}_${ts}",
            quadCorners = corners,
        )

        return ProcessedCardImage(
            flattenedBitmap = warpedBitmap,
            savedFilePath = mainFile.absolutePath,
            cornerCropPaths = cornerCrops,
            sharpnessScore = sharpness,
            glareRatio = glareRatio,
            perspectiveWarped = warped,
            estimatedLeftPct = estLeftPct,
            estimatedTopPct = estTopPct,
        )
    }

    /**
     * Lightweight real-time sharpness check for CameraX ImageAnalysis luma plane.
     */
    fun estimateLumaSharpness(yBytes: ByteArray, width: Int, height: Int, rowStride: Int): Double {
        if (width < 32 || height < 32) return 0.0
        val x0 = width / 4
        val x1 = (width * 3) / 4
        val y0 = height / 4
        val y1 = (height * 3) / 4
        val step = 4
        var sum = 0.0
        var sumSq = 0.0
        var count = 0

        var y = y0 + step
        while (y < y1 - step) {
            val rowOff = y * rowStride
            val prevOff = (y - step) * rowStride
            val nextOff = (y + step) * rowStride
            var x = x0 + step
            while (x < x1 - step) {
                if (nextOff + x < yBytes.size && prevOff + x >= 0) {
                    val c = yBytes[rowOff + x].toInt() and 0xFF
                    val l = yBytes[rowOff + x - step].toInt() and 0xFF
                    val r = yBytes[rowOff + x + step].toInt() and 0xFF
                    val u = yBytes[prevOff + x].toInt() and 0xFF
                    val d = yBytes[nextOff + x].toInt() and 0xFF
                    val lap = (4 * c - l - r - u - d).toDouble()
                    sum += lap
                    sumSq += lap * lap
                    count++
                }
                x += step
            }
            y += step
        }
        if (count == 0) return 0.0
        val mean = sum / count
        return (sumSq / count) - (mean * mean)
    }

    private fun estimateCenteringPct(bitmap: Bitmap): Pair<Double, Double> {
        return runCatching {
            val mat = Mat()
            val gray = Mat()
            val gradX = Mat()
            val gradY = Mat()
            Utils.bitmapToMat(bitmap, mat)
            Imgproc.cvtColor(mat, gray, Imgproc.COLOR_RGBA2GRAY)
            Imgproc.Sobel(gray, gradX, CvType.CV_32F, 1, 0, 3)
            Imgproc.Sobel(gray, gradY, CvType.CV_32F, 0, 1, 3)
            Core.convertScaleAbs(gradX, gradX)
            Core.convertScaleAbs(gradY, gradY)

            val w = gray.cols()
            val h = gray.rows()
            val minMarginX = (w * 0.025).toInt().coerceAtLeast(3)
            val maxMarginX = (w * 0.18).toInt().coerceAtLeast(minMarginX + 4)
            val minMarginY = (h * 0.025).toInt().coerceAtLeast(3)
            val maxMarginY = (h * 0.18).toInt().coerceAtLeast(minMarginY + 4)

            val midYStart = (h * 0.2).toInt()
            val midYEnd = (h * 0.8).toInt()
            val midXStart = (w * 0.2).toInt()
            val midXEnd = (w * 0.8).toInt()

            var bestLeft = minMarginX
            var bestLeftScore = -1.0
            for (x in minMarginX until maxMarginX) {
                val colMean = Core.mean(gradX.submat(midYStart, midYEnd, x, x + 1)).`val`[0]
                if (colMean > bestLeftScore) {
                    bestLeftScore = colMean
                    bestLeft = x
                }
            }

            var bestRightDist = minMarginX
            var bestRightScore = -1.0
            for (d in minMarginX until maxMarginX) {
                val x = w - 1 - d
                val colMean = Core.mean(gradX.submat(midYStart, midYEnd, x, x + 1)).`val`[0]
                if (colMean > bestRightScore) {
                    bestRightScore = colMean
                    bestRightDist = d
                }
            }

            var bestTop = minMarginY
            var bestTopScore = -1.0
            for (y in minMarginY until maxMarginY) {
                val rowMean = Core.mean(gradY.submat(y, y + 1, midXStart, midXEnd)).`val`[0]
                if (rowMean > bestTopScore) {
                    bestTopScore = rowMean
                    bestTop = y
                }
            }

            var bestBottomDist = minMarginY
            var bestBottomScore = -1.0
            for (d in minMarginY until maxMarginY) {
                val y = h - 1 - d
                val rowMean = Core.mean(gradY.submat(y, y + 1, midXStart, midXEnd)).`val`[0]
                if (rowMean > bestBottomScore) {
                    bestBottomScore = rowMean
                    bestBottomDist = d
                }
            }

            mat.release()
            gray.release()
            gradX.release()
            gradY.release()

            val leftPct = ((bestLeft.toDouble() / (bestLeft + bestRightDist).coerceAtLeast(1)) * 100.0)
                .coerceIn(35.0, 65.0)
            val topPct = ((bestTop.toDouble() / (bestTop + bestBottomDist).coerceAtLeast(1)) * 100.0)
                .coerceIn(35.0, 65.0)
            Pair(round(leftPct * 10.0) / 10.0, round(topPct * 10.0) / 10.0)
        }.getOrDefault(Pair(50.0, 50.0))
    }

    private fun computeLaplacianVariance(gray: Mat): Double {
        val lap = Mat()
        Imgproc.Laplacian(gray, lap, CvType.CV_64F)
        val mean = MatOfDouble()
        val std = MatOfDouble()
        Core.meanStdDev(lap, mean, std)
        val sigma = std.get(0, 0)?.getOrNull(0) ?: 0.0
        lap.release()
        mean.release()
        std.release()
        return sigma * sigma
    }

    private fun computeGlareRatio(gray: Mat): Double {
        val bright = Mat()
        Imgproc.threshold(gray, bright, 245.0, 255.0, Imgproc.THRESH_BINARY)
        val nonZero = Core.countNonZero(bright).toDouble()
        val total = (gray.rows() * gray.cols()).toDouble().coerceAtLeast(1.0)
        bright.release()
        return nonZero / total
    }

    /**
     * Two-stage card segmentation resilient to textured desk mats & metallic refractors:
     * 1) LAB color-distance from outer perimeter background + HSV saturation foreground mask
     *    with rotated minAreaRect quad extraction.
     * 2) Multi-scale Canny contour fallback for white/light cards on clean dark surfaces.
     */
    private fun detectCardCorners(bgr: Mat, gray: Mat): List<Point>? {
        detectByForegroundColorMask(bgr)?.let { return it }
        return detectByCannyContours(gray)
    }

    private fun detectByForegroundColorMask(bgr: Mat): List<Point>? {
        val h = bgr.rows()
        val w = bgr.cols()
        if (h < 80 || w < 80) return null

        val lab = Mat()
        Imgproc.cvtColor(bgr, lab, Imgproc.COLOR_BGR2Lab)
        val lab32 = Mat()
        lab.convertTo(lab32, CvType.CV_32FC3)

        // Sample thin outer 4% border strip as background reference color
        val borderMask = Mat.zeros(h, w, CvType.CV_8UC1)
        val bx = (w * 0.04).toInt().coerceAtLeast(3)
        val by = (h * 0.04).toInt().coerceAtLeast(3)
        borderMask.submat(0, by, 0, w).setTo(org.opencv.core.Scalar(255.0))
        borderMask.submat(h - by, h, 0, w).setTo(org.opencv.core.Scalar(255.0))
        borderMask.submat(0, h, 0, bx).setTo(org.opencv.core.Scalar(255.0))
        borderMask.submat(0, h, w - bx, w).setTo(org.opencv.core.Scalar(255.0))

        val bgMean = Core.mean(lab32, borderMask)
        val bgScalar = org.opencv.core.Scalar(bgMean.`val`[0], bgMean.`val`[1], bgMean.`val`[2])

        val diff = Mat()
        Core.absdiff(lab32, bgScalar, diff)
        val channels = ArrayList<Mat>(3)
        Core.split(diff, channels)

        // Weighted LAB distance (emphasize chroma a/b so colored/gold cards pop off gray/black mats)
        val dist = Mat()
        val chroma = Mat()
        Core.addWeighted(channels[1], 1.5, channels[2], 1.5, 0.0, chroma)
        Core.addWeighted(channels[0], 0.8, chroma, 1.0, 0.0, dist)

        val dist8 = Mat()
        Core.normalize(dist, dist8, 0.0, 255.0, Core.NORM_MINMAX, CvType.CV_8UC1)
        val blurred = Mat()
        Imgproc.GaussianBlur(dist8, blurred, Size(7.0, 7.0), 0.0)
        val fgMask = Mat()
        Imgproc.threshold(blurred, fgMask, 0.0, 255.0, Imgproc.THRESH_BINARY or Imgproc.THRESH_OTSU)

        // Close interior gaps (player portrait / dark text) and open small mat speckles
        val closeKernel = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, Size(19.0, 19.0))
        val openKernel = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, Size(9.0, 9.0))
        Imgproc.morphologyEx(fgMask, fgMask, Imgproc.MORPH_CLOSE, closeKernel)
        Imgproc.morphologyEx(fgMask, fgMask, Imgproc.MORPH_OPEN, openKernel)

        val contours = mutableListOf<MatOfPoint>()
        val hierarchy = Mat()
        Imgproc.findContours(fgMask, contours, hierarchy, Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_SIMPLE)

        val imgArea = h.toDouble() * w.toDouble()
        var bestQuad: List<Point>? = null
        var bestArea = 0.0

        for (contour in contours) {
            val area = Imgproc.contourArea(contour)
            if (area < imgArea * 0.22 || area > imgArea * 0.94) continue
            val contour2f = MatOfPoint2f(*contour.toArray())
            val peri = Imgproc.arcLength(contour2f, true)
            val approx = MatOfPoint2f()
            Imgproc.approxPolyDP(contour2f, approx, 0.03 * peri, true)
            val quad: List<Point> = if (approx.toList().size == 4) {
                orderQuadPoints(approx.toList())
            } else {
                val rotRect = Imgproc.minAreaRect(contour2f)
                val boxPts = Array(4) { Point() }
                rotRect.points(boxPts)
                orderQuadPoints(boxPts.toList())
            }
            if (isValidCardAspect(quad) && area > bestArea) {
                bestArea = area
                bestQuad = quad
            }
            contour2f.release()
            approx.release()
        }

        lab.release()
        lab32.release()
        borderMask.release()
        diff.release()
        channels.forEach { it.release() }
        dist.release()
        chroma.release()
        dist8.release()
        blurred.release()
        fgMask.release()
        closeKernel.release()
        openKernel.release()
        hierarchy.release()
        contours.forEach { it.release() }

        return bestQuad
    }

    private fun detectByCannyContours(gray: Mat): List<Point>? {
        val blurred = Mat()
        val edges = Mat()
        Imgproc.GaussianBlur(gray, blurred, Size(5.0, 5.0), 0.0)
        Imgproc.Canny(blurred, edges, 45.0, 140.0)

        val kernel = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, Size(7.0, 7.0))
        Imgproc.dilate(edges, edges, kernel)

        val contours = mutableListOf<MatOfPoint>()
        val hierarchy = Mat()
        Imgproc.findContours(edges, contours, hierarchy, Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_SIMPLE)

        val imgArea = gray.rows().toDouble() * gray.cols().toDouble()
        var bestQuad: List<Point>? = null
        var bestArea = 0.0

        for (contour in contours) {
            val area = Imgproc.contourArea(contour)
            if (area < imgArea * 0.25 || area > imgArea * 0.94) continue
            val contour2f = MatOfPoint2f(*contour.toArray())
            val peri = Imgproc.arcLength(contour2f, true)
            val approx = MatOfPoint2f()
            Imgproc.approxPolyDP(contour2f, approx, 0.025 * peri, true)
            val pts = approx.toList()
            if (pts.size == 4 && area > bestArea) {
                val ordered = orderQuadPoints(pts)
                if (isValidCardAspect(ordered)) {
                    bestArea = area
                    bestQuad = ordered
                }
            }
            contour2f.release()
            approx.release()
        }

        blurred.release()
        edges.release()
        kernel.release()
        hierarchy.release()
        contours.forEach { it.release() }

        return bestQuad
    }

    private fun orderQuadPoints(pts: List<Point>): List<Point> {
        val topLeft = pts.minBy { it.x + it.y }
        val bottomRight = pts.maxBy { it.x + it.y }
        val topRight = pts.minBy { it.y - it.x }
        val bottomLeft = pts.maxBy { it.y - it.x }
        return listOf(topLeft, topRight, bottomRight, bottomLeft)
    }

    private fun isValidCardAspect(ordered: List<Point>): Boolean {
        val width = hypot(ordered[1].x - ordered[0].x, ordered[1].y - ordered[0].y)
        val height = hypot(ordered[3].x - ordered[0].x, ordered[3].y - ordered[0].y)
        if (width < 40 || height < 40) return false
        val ratio = minOf(width, height) / maxOf(width, height)
        return ratio in 0.55..0.88
    }

    internal data class CornerCropRect(
        val tag: String,
        val x: Int,
        val y: Int,
        val width: Int,
        val height: Int,
    )

    /**
     * Pure coordinate mapper for extracting full-resolution corner crops around detected
     * quad corners [tl, tr, br, bl] in ROI bitmap space (preserving macro fidelity rather
     * than cropping from the downscaled 750x1050 warped card).
     */
    internal fun computeFullResCornerCropRects(
        roiWidth: Int,
        roiHeight: Int,
        quadCorners: List<Pair<Double, Double>>?,
    ): List<CornerCropRect> {
        if (roiWidth <= 0 || roiHeight <= 0) return emptyList()
        if (quadCorners == null || quadCorners.size != 4) {
            val cropW = (roiWidth * 0.22f).toInt().coerceIn(80.coerceAtMost(roiWidth), (roiWidth / 2).coerceAtLeast(1))
            val cropH = (roiHeight * 0.18f).toInt().coerceIn(80.coerceAtMost(roiHeight), (roiHeight / 2).coerceAtLeast(1))
            return listOf(
                CornerCropRect("tl", 0, 0, cropW, cropH),
                CornerCropRect("tr", (roiWidth - cropW).coerceAtLeast(0), 0, cropW, cropH),
                CornerCropRect("br", (roiWidth - cropW).coerceAtLeast(0), (roiHeight - cropH).coerceAtLeast(0), cropW, cropH),
                CornerCropRect("bl", 0, (roiHeight - cropH).coerceAtLeast(0), cropW, cropH),
            )
        }

        val (tl, tr, br, bl) = quadCorners
        val topW = hypot(tr.first - tl.first, tr.second - tl.second)
        val botW = hypot(br.first - bl.first, br.second - bl.second)
        val leftH = hypot(bl.first - tl.first, bl.second - tl.second)
        val rightH = hypot(br.first - tr.first, br.second - tr.second)
        val cardW = (topW + botW) / 2.0
        val cardH = (leftH + rightH) / 2.0

        val maxW = (roiWidth / 2).coerceAtLeast(1)
        val maxH = (roiHeight / 2).coerceAtLeast(1)
        val cropW = (cardW * 0.24).toInt().coerceIn(120.coerceAtMost(maxW), maxW)
        val cropH = (cardH * 0.20).toInt().coerceIn(120.coerceAtMost(maxH), maxH)

        // Include ~15% outer margin beyond the corner apex so the full corner tip + border edge stay intact
        val specs = listOf(
            Triple("tl", tl, Pair(0.15, 0.15)),
            Triple("tr", tr, Pair(0.85, 0.15)),
            Triple("br", br, Pair(0.85, 0.85)),
            Triple("bl", bl, Pair(0.15, 0.85)),
        )
        return specs.map { (tag, pt, anchor) ->
            val rawX = (pt.first - cropW * anchor.first).toInt()
            val rawY = (pt.second - cropH * anchor.second).toInt()
            val x = rawX.coerceIn(0, (roiWidth - cropW).coerceAtLeast(0))
            val y = rawY.coerceIn(0, (roiHeight - cropH).coerceAtLeast(0))
            val actualW = cropW.coerceAtMost(roiWidth - x).coerceAtLeast(1)
            val actualH = cropH.coerceAtMost(roiHeight - y).coerceAtLeast(1)
            CornerCropRect(tag, x, y, actualW, actualH)
        }
    }

    private fun sliceCornerCrops(
        bitmap: Bitmap,
        dir: File,
        prefix: String,
        quadCorners: List<Point>? = null,
    ): List<String> {
        val rects = computeFullResCornerCropRects(
            roiWidth = bitmap.width,
            roiHeight = bitmap.height,
            quadCorners = quadCorners?.map { it.x to it.y },
        )
        return rects.mapNotNull { rect ->
            runCatching {
                val crop = Bitmap.createBitmap(bitmap, rect.x, rect.y, rect.width, rect.height)
                val outFile = File(dir, "${prefix}_${rect.tag}.jpg")
                saveJpeg(crop, outFile, quality = 95)
                outFile.absolutePath
            }.getOrNull()
        }
    }

    private fun saveJpeg(bitmap: Bitmap, file: File, quality: Int = 92) {
        FileOutputStream(file).use { out ->
            bitmap.compress(Bitmap.CompressFormat.JPEG, quality, out)
        }
    }
}
