package com.cardscrape.app.vision

import android.graphics.Bitmap
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

data class LocalOcrOutput(
    val fullText: String,
    val detectedCertNumber: String?,
)

object CardOcrScanner {
    private val textRecognizer by lazy {
        TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    }
    private val barcodeScanner by lazy {
        BarcodeScanning.getClient()
    }

    suspend fun scanBitmap(bitmap: Bitmap): LocalOcrOutput {
        val image = InputImage.fromBitmap(bitmap, 0)
        val ocrText = runTextRecognition(image)
        val barcodeVal = runBarcodeScan(image)
        val certFromText = Regex("""\b(\d{8,10})\b""").find(ocrText)?.groupValues?.getOrNull(1)
        val cert = barcodeVal?.takeIf { it.all(Char::isDigit) && it.length in 7..12 } ?: certFromText
        return LocalOcrOutput(fullText = ocrText, detectedCertNumber = cert)
    }

    private suspend fun runTextRecognition(image: InputImage): String =
        suspendCancellableCoroutine { cont ->
            textRecognizer.process(image)
                .addOnSuccessListener { result ->
                    if (cont.isActive) cont.resume(result.text.trim())
                }
                .addOnFailureListener {
                    if (cont.isActive) cont.resume("")
                }
        }

    private suspend fun runBarcodeScan(image: InputImage): String? =
        suspendCancellableCoroutine { cont ->
            barcodeScanner.process(image)
                .addOnSuccessListener { barcodes ->
                    val raw = barcodes.firstOrNull()?.rawValue
                    if (cont.isActive) cont.resume(raw)
                }
                .addOnFailureListener {
                    if (cont.isActive) cont.resume(null)
                }
        }
}
