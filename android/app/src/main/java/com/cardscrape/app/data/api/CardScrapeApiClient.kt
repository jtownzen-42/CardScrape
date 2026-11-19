package com.cardscrape.app.data.api

import com.cardscrape.app.data.model.BetaFeedbackRequest
import com.cardscrape.app.data.model.BetaFeedbackResponse
import com.cardscrape.app.data.model.GradeEstimateRequest
import com.cardscrape.app.data.model.GradeEstimateResponse
import com.cardscrape.app.data.model.IdentifyResponse
import com.cardscrape.app.data.model.MarketCompsRequest
import com.cardscrape.app.data.model.MarketCompsResponse
import com.cardscrape.app.data.model.ProviderStatus
import com.cardscrape.app.data.model.RoiRequest
import com.cardscrape.app.data.model.RoiResponse
import com.cardscrape.app.data.model.TokenUpdateRequest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.util.concurrent.TimeUnit

class CardScrapeApiClient {
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }

    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .writeTimeout(25, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()
    private val jpegMediaType = "image/jpeg".toMediaType()

    suspend fun checkHealth(baseUrl: String): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder().url("${baseUrl.trimEnd('/')}/health").get().build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                resp.body?.string() ?: "{}"
            }
        }
    }

    suspend fun getProviders(baseUrl: String): Result<List<ProviderStatus>> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder().url("${baseUrl.trimEnd('/')}/api/v1/providers").get().build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                val body = resp.body?.string() ?: "[]"
                json.decodeFromString<List<ProviderStatus>>(body)
            }
        }
    }

    suspend fun updateTokens(
        baseUrl: String,
        payload: TokenUpdateRequest,
        adminPin: String = "",
    ): Result<List<ProviderStatus>> =
        withContext(Dispatchers.IO) {
            runCatching {
                val body = json.encodeToString(payload).toRequestBody(jsonMediaType)
                val builder = Request.Builder()
                    .url("${baseUrl.trimEnd('/')}/api/v1/providers/tokens")
                    .post(body)
                if (adminPin.isNotBlank()) {
                    builder.header("X-Beta-Admin-Pin", adminPin.trim())
                }
                val req = builder.build()
                client.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) error("HTTP ${resp.code}")
                    json.decodeFromString<List<ProviderStatus>>(resp.body?.string() ?: "[]")
                }
            }
        }

    suspend fun submitBetaFeedback(
        baseUrl: String,
        payload: BetaFeedbackRequest,
    ): Result<BetaFeedbackResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/beta/feedback")
                .post(json.encodeToString(payload).toRequestBody(jsonMediaType))
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<BetaFeedbackResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }

    suspend fun submitBetaFeedbackWithPhotos(
        baseUrl: String,
        payload: BetaFeedbackRequest,
        frontImagePath: String?,
        backImagePath: String?,
        cornerCropPaths: List<String>,
    ): Result<BetaFeedbackResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val multipart = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("payload_json", json.encodeToString(payload))
            frontImagePath?.let { path ->
                val f = File(path)
                if (f.exists()) multipart.addFormDataPart("front_image", f.name, f.asRequestBody(jpegMediaType))
            }
            backImagePath?.let { path ->
                val f = File(path)
                if (f.exists()) multipart.addFormDataPart("back_image", f.name, f.asRequestBody(jpegMediaType))
            }
            cornerCropPaths.forEach { path ->
                val f = File(path)
                if (f.exists()) multipart.addFormDataPart("corner_images", f.name, f.asRequestBody(jpegMediaType))
            }
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/beta/feedback-with-photos")
                .post(multipart.build())
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<BetaFeedbackResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }

    suspend fun identify(
        baseUrl: String,
        ocrText: String,
        slabCert: String?,
        frontImagePath: String?,
        backImagePath: String?,
    ): Result<IdentifyResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val multipart = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("ocr_text", ocrText)
            if (!slabCert.isNullOrBlank()) {
                multipart.addFormDataPart("slab_cert", slabCert)
            }
            frontImagePath?.let { path ->
                val f = File(path)
                if (f.exists()) {
                    multipart.addFormDataPart("front_image", f.name, f.asRequestBody(jpegMediaType))
                }
            }
            backImagePath?.let { path ->
                val f = File(path)
                if (f.exists()) {
                    multipart.addFormDataPart("back_image", f.name, f.asRequestBody(jpegMediaType))
                }
            }
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/identify")
                .post(multipart.build())
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<IdentifyResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }

    suspend fun estimateGrade(
        baseUrl: String,
        payload: GradeEstimateRequest,
    ): Result<GradeEstimateResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/grade/estimate")
                .post(json.encodeToString(payload).toRequestBody(jsonMediaType))
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<GradeEstimateResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }

    suspend fun inspectImages(
        baseUrl: String,
        frontLeftPct: Double,
        frontTopPct: Double,
        backLeftPct: Double,
        backTopPct: Double,
        hasBackMeasurement: Boolean,
        hasRakingLight: Boolean,
        frontImagePath: String?,
        backImagePath: String?,
        cornerCropPaths: List<String>,
    ): Result<GradeEstimateResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val multipart = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("front_left_pct", frontLeftPct.toString())
                .addFormDataPart("front_top_pct", frontTopPct.toString())
                .addFormDataPart("back_left_pct", backLeftPct.toString())
                .addFormDataPart("back_top_pct", backTopPct.toString())
                .addFormDataPart("has_back_measurement", hasBackMeasurement.toString())
                .addFormDataPart("has_raking_light", hasRakingLight.toString())
            frontImagePath?.let { path ->
                val f = File(path)
                if (f.exists()) multipart.addFormDataPart("front_image", f.name, f.asRequestBody(jpegMediaType))
            }
            backImagePath?.let { path ->
                val f = File(path)
                if (f.exists()) multipart.addFormDataPart("back_image", f.name, f.asRequestBody(jpegMediaType))
            }
            cornerCropPaths.forEach { path ->
                val f = File(path)
                if (f.exists()) multipart.addFormDataPart("corner_images", f.name, f.asRequestBody(jpegMediaType))
            }
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/grade/inspect-images")
                .post(multipart.build())
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<GradeEstimateResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }

    suspend fun fetchComps(
        baseUrl: String,
        payload: MarketCompsRequest,
    ): Result<MarketCompsResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/market/comps")
                .post(json.encodeToString(payload).toRequestBody(jsonMediaType))
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<MarketCompsResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }

    suspend fun evaluateRoi(
        baseUrl: String,
        payload: RoiRequest,
    ): Result<RoiResponse> = withContext(Dispatchers.IO) {
        runCatching {
            val req = Request.Builder()
                .url("${baseUrl.trimEnd('/')}/api/v1/roi/evaluate")
                .post(json.encodeToString(payload).toRequestBody(jsonMediaType))
                .build()
            client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("HTTP ${resp.code}")
                json.decodeFromString<RoiResponse>(resp.body?.string() ?: error("Empty response"))
            }
        }
    }
}
