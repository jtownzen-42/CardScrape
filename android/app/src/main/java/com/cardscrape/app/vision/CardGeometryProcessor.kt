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

    fun loadBitmapFromUri(context: Context, uri: Uri, maxDim: Int = 2000): Bitmap? {
        val raw = context.contentResolver.openInputStream(uri)?.use { stream ->
            BitmapFactory.decodeStream(stream)
        } ?: return null
        return scaleDownIfNeeded(raw, maxDim)
    }

    fun scaleDownIfNeeded(bitmap: Bitmap, maxDim: Int = 2000): Bitmap {
        val largest = maxOf(bitmap.width, bitmap.height)
        if (largest <= maxDim) return bitmap
        val scale = maxDim.toFloat() / largest.toFloat()
        val w = (bitmap.width * scale).toInt().coerceAtLeast(1)
        val h = (bitmap.height * scale).toInt().coerceAtLeast(1)
        return Bitmap.createScaledBitmap(bitmap, w, h, true)
    }

    /**
     * Detect card 4-corner quad using OpenCV, apply perspective warp into standard
     * 2.5 : 3.5 card proportions (750 x 1050), extract 4 full-res corner crops, and
     * measure Laplacian sharpness + glare ratio.
     */
    fun processCardBitmap(
        context: Context,
        inputBitmap: Bitmap,
        slotTag: String,
    ): ProcessedCardImage {
        val cardsDir = File(context.filesDir, "scans").apply { mkdirs() }
        val ts = System.currentTimeMillis()
        val mainFile = File(cardsDir, "${slotTag}_${ts}.jpg")

        if (!ensureOpenCv()) {
            saveJpeg(inputBitmap, mainFile)
            val crops = sliceCornerCrops(inputBitmap, cardsDir, "${slotTag}_${ts}")
            return ProcessedCardImage(
                flattenedBitmap = inputBitmap,
                savedFilePath = mainFile.absolutePath,
                cornerCropPaths = crops,
                sharpnessScore = 100.0,
                glareRatio = 0.0,
                perspectiveWarped = false,
            )
        }

        val srcMat = Mat()
        Utils.bitmapToMat(inputBitmap, srcMat)
        val gray = Mat()
        Imgproc.cvtColor(srcMat, gray, Imgproc.COLOR_RGBA2GRAY)

        val sharpness = computeLaplacianVariance(gray)
        val glareRatio = computeGlareRatio(gray)

        val corners = detectCardCorners(gray)
        var warpedBitmap = inputBitmap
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
        gray.release()

        val (estLeftPct, estTopPct) = estimateCenteringPct(warpedBitmap)

        saveJpeg(warpedBitmap, mainFile)
        val cornerCrops = sliceCornerCrops(warpedBitmap, cardsDir, "${slotTag}_${ts}")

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
     * Estimate initial L/R and T/B border centering percentages using Sobel gradient
     * projection profiles along the outer 18% margins of the flattened card.
     */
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
            Pair(kotlin.math.round(leftPct * 10.0) / 10.0, kotlin.math.round(topPct * 10.0) / 10.0)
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

    private fun detectCardCorners(gray: Mat): List<Point>? {
        val blurred = Mat()
        val edges = Mat()
        Imgproc.GaussianBlur(gray, blurred, Size(5.0, 5.0), 0.0)
        Imgproc.Canny(blurred, edges, 50.0, 150.0)

        val kernel = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, Size(5.0, 5.0))
        Imgproc.dilate(edges, edges, kernel)

        val contours = mutableListOf<MatOfPoint>()
        val hierarchy = Mat()
        Imgproc.findContours(edges, contours, hierarchy, Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_SIMPLE)

        val imgArea = gray.rows().toDouble() * gray.cols().toDouble()
        var bestQuad: List<Point>? = null
        var bestArea = 0.0

        for (contour in contours) {
            val area = Imgproc.contourArea(contour)
            if (area < imgArea * 0.15) continue
            val contour2f = MatOfPoint2f(*contour.toArray())
            val peri = Imgproc.arcLength(contour2f, true)
            val approx = MatOfPoint2f()
            Imgproc.approxPolyDP(contour2f, approx, 0.02 * peri, true)
            val pts = approx.toList()
            if (pts.size == 4 && area > bestArea) {
                bestArea = area
                bestQuad = orderQuadPoints(pts)
            }
            contour2f.release()
            approx.release()
        }

        blurred.release()
        edges.release()
        kernel.release()
        hierarchy.release()
        contours.forEach { it.release() }

        return bestQuad?.takeIf { isValidCardAspect(it) }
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
        // Standard 2.5 x 3.5 card ratio is ~0.714; allow perspective tolerance
        return ratio in 0.50..0.90
    }

    private fun sliceCornerCrops(bitmap: Bitmap, dir: File, prefix: String): List<String> {
        val w = bitmap.width
        val h = bitmap.height
        val cropW = (w * 0.22f).toInt().coerceIn(80, w / 2)
        val cropH = (h * 0.18f).toInt().coerceIn(80, h / 2)
        val coords = listOf(
            "tl" to Pair(0, 0),
            "tr" to Pair(w - cropW, 0),
            "br" to Pair(w - cropW, h - cropH),
            "bl" to Pair(0, h - cropH),
        )
        return coords.mapNotNull { (tag, origin) ->
            runCatching {
                val crop = Bitmap.createBitmap(bitmap, origin.first, origin.second, cropW, cropH)
                val outFile = File(dir, "${prefix}_${tag}.jpg")
                saveJpeg(crop, outFile, quality = 94)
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
