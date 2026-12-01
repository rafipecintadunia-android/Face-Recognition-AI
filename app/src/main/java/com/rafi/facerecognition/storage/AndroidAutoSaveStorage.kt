package com.rafi.facerecognition.storage

import android.content.ContentValues
import android.content.Context
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import java.io.File
import java.io.FileOutputStream
import java.io.IOException

object AndroidAutoSaveStorage {

    fun saveBytesAuto(
        context: Context,
        fileName: String,
        bytes: ByteArray,
        mimeType: String = "application/octet-stream",
        subFolder: String = "FaceRecognitionAI"
    ): Result<Uri> = runCatching {
        val isImage = mimeType.startsWith("image/")
        val baseDir = if (isImage) Environment.DIRECTORY_PICTURES else Environment.DIRECTORY_DOWNLOADS

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val collection = if (isImage) {
                MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            } else {
                MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            }

            val relativePath = "$baseDir/$subFolder"
            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
                put(MediaStore.MediaColumns.RELATIVE_PATH, relativePath)
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }

            val resolver = context.contentResolver
            val itemUri = resolver.insert(collection, values)
                ?: throw IOException("Gagal membuat entri MediaStore untuk $fileName")

            try {
                resolver.openOutputStream(itemUri, "w")?.use { out ->
                    out.write(bytes)
                    out.flush()
                } ?: throw IOException("Gagal membuka output stream untuk $itemUri")

                values.clear()
                values.put(MediaStore.MediaColumns.IS_PENDING, 0)
                resolver.update(itemUri, values, null, null)
                itemUri
            } catch (e: Exception) {
                resolver.delete(itemUri, null, null)
                throw e
            }
        } else {
            @Suppress("DEPRECATION")
            val publicDir = File(
                Environment.getExternalStoragePublicDirectory(baseDir),
                subFolder
            )
            if (!publicDir.exists() && !publicDir.mkdirs()) {
                throw IOException("Gagal membuat folder penyimpanan ${publicDir.absolutePath}")
            }

            val outFile = File(publicDir, fileName)
            FileOutputStream(outFile).use { fos ->
                fos.write(bytes)
                fos.flush()
            }

            MediaScannerConnection.scanFile(
                context.applicationContext,
                arrayOf(outFile.absolutePath),
                arrayOf(mimeType),
                null
            )
            Uri.fromFile(outFile)
        }
    }
}
