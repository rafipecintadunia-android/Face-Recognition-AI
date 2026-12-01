package com.rafi.facerecognition.storage

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable
fun SimpanPanelScreen(
    fileName: String,
    dataBytes: ByteArray,
    mimeType: String = "image/jpeg",
    modifier: Modifier = Modifier
) {
    var statusText by remember { mutableStateOf("Siap menyimpan: $fileName") }

    Column(
        modifier = modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(text = statusText)
        SimpanButton(
            fileName = fileName,
            dataBytes = dataBytes,
            mimeType = mimeType
        )
    }
}
