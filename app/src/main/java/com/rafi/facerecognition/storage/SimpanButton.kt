package com.rafi.facerecognition.storage

import android.widget.Toast
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalContext

@Composable
fun SimpanButton(
    fileName: String,
    dataBytes: ByteArray,
    mimeType: String = "image/jpeg"
) {
    val context = LocalContext.current

    Button(
        onClick = {
            if (dataBytes.isEmpty()) {
                Toast.makeText(context, "Belum ada data file untuk disimpan", Toast.LENGTH_SHORT).show()
                return@Button
            }
            AutoSaveAction.onSimpanClicked(
                context = context,
                fileName = fileName,
                bytes = dataBytes,
                mimeType = mimeType,
                subFolder = "FaceRecognitionAI"
            )
        }
    ) {
        Text("Simpan")
    }
}
