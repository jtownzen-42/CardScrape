package com.cardscrape.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.cardscrape.app.ui.CardScrapeApp
import com.cardscrape.app.ui.theme.CardScrapeTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            CardScrapeTheme {
                CardScrapeApp()
            }
        }
    }
}
