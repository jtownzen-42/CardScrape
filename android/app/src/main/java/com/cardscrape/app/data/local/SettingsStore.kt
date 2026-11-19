package com.cardscrape.app.data.local

import android.content.Context
import com.cardscrape.app.data.model.GraderTierFee
import com.cardscrape.app.data.model.UserFeeSettings

class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("cardscrape_settings", Context.MODE_PRIVATE)

    fun load(): UserFeeSettings {
        return UserFeeSettings(
            backendUrl = prefs.getString("backend_url", "http://127.0.0.1:8088") ?: "http://127.0.0.1:8088",
            psaValueFee = prefs.getFloat("psa_value_fee", 39.99f).toDouble(),
            sgcStandardFee = prefs.getFloat("sgc_standard_fee", 50.0f).toDouble(),
            cgcEconomyFee = prefs.getFloat("cgc_economy_fee", 20.0f).toDouble(),
            bgsStandardFee = prefs.getFloat("bgs_standard_fee", 35.0f).toDouble(),
            tagStandardFee = prefs.getFloat("tag_standard_fee", 29.95f).toDouble(),
            shippingTotal = prefs.getFloat("shipping_total", 22.0f).toDouble(),
            batchSize = prefs.getInt("batch_size", 1).coerceAtLeast(1),
            sellingFeePct = prefs.getFloat("selling_fee_pct", 0.1325f).toDouble(),
            personalCollectionHold = prefs.getBoolean("pc_hold", false),
            testerId = (prefs.getString("tester_id", "jason") ?: "jason").ifBlank { "jason" },
            betaTesterMode = prefs.getBoolean("beta_tester_mode", true),
            uploadBetaPhotos = prefs.getBoolean("upload_beta_photos", false),
            betaAdminPin = prefs.getString("beta_admin_pin", "") ?: "",
        )
    }

    fun save(settings: UserFeeSettings) {
        prefs.edit()
            .putString("backend_url", settings.backendUrl.trim().trimEnd('/'))
            .putFloat("psa_value_fee", settings.psaValueFee.toFloat())
            .putFloat("sgc_standard_fee", settings.sgcStandardFee.toFloat())
            .putFloat("cgc_economy_fee", settings.cgcEconomyFee.toFloat())
            .putFloat("bgs_standard_fee", settings.bgsStandardFee.toFloat())
            .putFloat("tag_standard_fee", settings.tagStandardFee.toFloat())
            .putFloat("shipping_total", settings.shippingTotal.toFloat())
            .putInt("batch_size", settings.batchSize.coerceAtLeast(1))
            .putFloat("selling_fee_pct", settings.sellingFeePct.toFloat())
            .putBoolean("pc_hold", settings.personalCollectionHold)
            .putString("tester_id", settings.testerId.trim().ifBlank { "jason" })
            .putBoolean("beta_tester_mode", settings.betaTesterMode)
            .putBoolean("upload_beta_photos", settings.uploadBetaPhotos)
            .putString("beta_admin_pin", settings.betaAdminPin.trim())
            .apply()
    }

    fun toCustomFees(settings: UserFeeSettings): List<GraderTierFee> = listOf(
        GraderTierFee("PSA", "Value", settings.psaValueFee, 500.0),
        GraderTierFee("PSA", "Standard", maxOf(settings.psaValueFee + 20.0, 59.99), 1000.0),
        GraderTierFee("PSA", "Priority", maxOf(settings.psaValueFee + 40.0, 79.99), 1500.0),
        GraderTierFee("SGC", "Standard", settings.sgcStandardFee, 1500.0),
        GraderTierFee("CGC", "Economy", settings.cgcEconomyFee, 1000.0),
        GraderTierFee("BGS", "Standard", settings.bgsStandardFee, 1000.0),
        GraderTierFee("TAG", "Value", settings.tagStandardFee, null),
    )
}
