package com.rafi.facerecognition.storage

import android.content.Context
import android.widget.Toast

object AutoSaveAction {

    fun onSimpanClicked(
        context: Context,
        fileName: String,
        bytes: ByteArray,
        mimeType: String = "image/jpeg",
        subFolder: String = "FaceRecognitionAI",
        onSaved: ((String) -> Unit)? = null
    ) {
        AndroidAutoSaveStorage.saveBytesAuto(
            context = context,
            fileName = fileName,
            bytes = bytes,
            mimeType = mimeType,
            subFolder = subFolder
        ).onSuccess { uri ->
            val message = "Tersimpan otomatis: $uri"
            Toast.makeText(context, message, Toast.LENGTH_SHORT).show()
            onSaved?.invoke(message)
        }.onFailure { err ->
            val message = "Gagal menyimpan: ${err.message ?: "error tidak diketahui"}"
            Toast.makeText(context, message, Toast.LENGTH_LONG).show()
        }
    }
}
