package com.cardscrape.app.data.local

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import com.cardscrape.app.data.model.BetaFeedbackRequest
import com.cardscrape.app.data.model.CardIdentity
import com.cardscrape.app.data.model.CenteringInput
import com.cardscrape.app.data.model.DefectInputs
import com.cardscrape.app.data.model.VaultCardRecord
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

class VaultRepository(context: Context) :
    SQLiteOpenHelper(context, "cardscrape_vault.db", null, 3) {

    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE vault_cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at_ms INTEGER NOT NULL,
                sport TEXT NOT NULL,
                player_name TEXT NOT NULL,
                identity_json TEXT NOT NULL,
                centering_json TEXT NOT NULL,
                defects_json TEXT NOT NULL,
                front_image_path TEXT,
                back_image_path TEXT,
                raking_image_path TEXT,
                corner_paths_json TEXT NOT NULL DEFAULT '[]',
                projected_psa_grade INTEGER NOT NULL,
                raw_value_usd REAL,
                psa9_value_usd REAL,
                psa10_value_usd REAL,
                verdict TEXT NOT NULL,
                grading_advantage_usd REAL,
                notes TEXT NOT NULL
            )
            """.trimIndent()
        )
        createBetaQueueTable(db)
    }

    private fun createBetaQueueTable(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS beta_feedback_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at_ms INTEGER NOT NULL,
                payload_json TEXT NOT NULL
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 2) {
            runCatching {
                db.execSQL("ALTER TABLE vault_cards ADD COLUMN corner_paths_json TEXT NOT NULL DEFAULT '[]'")
            }
        }
        if (oldVersion < 3) {
            createBetaQueueTable(db)
        }
    }

    fun enqueueBetaFeedback(payload: BetaFeedbackRequest): Long {
        val values = ContentValues().apply {
            put("created_at_ms", System.currentTimeMillis())
            put("payload_json", json.encodeToString(payload))
        }
        return writableDatabase.insert("beta_feedback_queue", null, values)
    }

    fun getQueuedBetaFeedback(): List<Pair<Long, BetaFeedbackRequest>> {
        val rows = mutableListOf<Pair<Long, BetaFeedbackRequest>>()
        readableDatabase.rawQuery(
            "SELECT id, payload_json FROM beta_feedback_queue ORDER BY created_at_ms ASC",
            null,
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getLong(0)
                val payload = runCatching {
                    json.decodeFromString<BetaFeedbackRequest>(cursor.getString(1))
                }.getOrNull()
                if (payload != null) rows += id to payload
            }
        }
        return rows
    }

    fun deleteQueuedBetaFeedback(id: Long) {
        writableDatabase.delete("beta_feedback_queue", "id = ?", arrayOf(id.toString()))
    }

    fun getQueuedBetaCount(): Int {
        readableDatabase.rawQuery("SELECT COUNT(*) FROM beta_feedback_queue", null).use { cursor ->
            return if (cursor.moveToFirst()) cursor.getInt(0) else 0
        }
    }

    fun saveCard(record: VaultCardRecord): Long {
        val values = ContentValues().apply {
            put("created_at_ms", record.createdAtEpochMs)
            put("sport", record.identity.sport.name)
            put("player_name", record.identity.playerName)
            put("identity_json", json.encodeToString(record.identity))
            put("centering_json", json.encodeToString(record.centering))
            put("defects_json", json.encodeToString(record.defects))
            put("front_image_path", record.frontImagePath)
            put("back_image_path", record.backImagePath)
            put("raking_image_path", record.rakingImagePath)
            put("corner_paths_json", json.encodeToString(record.cornerImagePaths))
            put("projected_psa_grade", record.projectedPsaGrade)
            if (record.rawValueUsd != null) put("raw_value_usd", record.rawValueUsd) else putNull("raw_value_usd")
            if (record.psa9ValueUsd != null) put("psa9_value_usd", record.psa9ValueUsd) else putNull("psa9_value_usd")
            if (record.psa10ValueUsd != null) put("psa10_value_usd", record.psa10ValueUsd) else putNull("psa10_value_usd")
            put("verdict", record.verdict)
            if (record.gradingAdvantageUsd != null) {
                put("grading_advantage_usd", record.gradingAdvantageUsd)
            } else {
                putNull("grading_advantage_usd")
            }
            put("notes", record.notes)
        }
        return if (record.id > 0L) {
            writableDatabase.update("vault_cards", values, "id = ?", arrayOf(record.id.toString()))
            record.id
        } else {
            writableDatabase.insert("vault_cards", null, values)
        }
    }

    fun getAllCards(): List<VaultCardRecord> {
        val rows = mutableListOf<VaultCardRecord>()
        readableDatabase.rawQuery(
            "SELECT * FROM vault_cards ORDER BY created_at_ms DESC",
            null,
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val identity = runCatching {
                    json.decodeFromString<CardIdentity>(cursor.getString(cursor.getColumnIndexOrThrow("identity_json")))
                }.getOrDefault(CardIdentity())
                val centering = runCatching {
                    json.decodeFromString<CenteringInput>(cursor.getString(cursor.getColumnIndexOrThrow("centering_json")))
                }.getOrDefault(CenteringInput())
                val defects = runCatching {
                    json.decodeFromString<DefectInputs>(cursor.getString(cursor.getColumnIndexOrThrow("defects_json")))
                }.getOrDefault(DefectInputs())

                fun optDouble(col: String): Double? {
                    val idx = cursor.getColumnIndexOrThrow(col)
                    return if (cursor.isNull(idx)) null else cursor.getDouble(idx)
                }

                val cornerPaths = runCatching {
                    val colIdx = cursor.getColumnIndex("corner_paths_json")
                    if (colIdx >= 0 && !cursor.isNull(colIdx)) {
                        json.decodeFromString<List<String>>(cursor.getString(colIdx))
                    } else emptyList()
                }.getOrDefault(emptyList())

                rows += VaultCardRecord(
                    id = cursor.getLong(cursor.getColumnIndexOrThrow("id")),
                    createdAtEpochMs = cursor.getLong(cursor.getColumnIndexOrThrow("created_at_ms")),
                    identity = identity,
                    frontImagePath = cursor.getString(cursor.getColumnIndexOrThrow("front_image_path")),
                    backImagePath = cursor.getString(cursor.getColumnIndexOrThrow("back_image_path")),
                    rakingImagePath = cursor.getString(cursor.getColumnIndexOrThrow("raking_image_path")),
                    cornerImagePaths = cornerPaths,
                    centering = centering,
                    defects = defects,
                    projectedPsaGrade = cursor.getInt(cursor.getColumnIndexOrThrow("projected_psa_grade")),
                    rawValueUsd = optDouble("raw_value_usd"),
                    psa9ValueUsd = optDouble("psa9_value_usd"),
                    psa10ValueUsd = optDouble("psa10_value_usd"),
                    verdict = cursor.getString(cursor.getColumnIndexOrThrow("verdict")),
                    gradingAdvantageUsd = optDouble("grading_advantage_usd"),
                    notes = cursor.getString(cursor.getColumnIndexOrThrow("notes")),
                )
            }
        }
        return rows
    }

    fun deleteCard(id: Long) {
        writableDatabase.delete("vault_cards", "id = ?", arrayOf(id.toString()))
    }
}
