package com.angel.championshud

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.view.ViewTreeObserver
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import org.json.JSONObject

/**
 * Unica pantalla de la app. La interfaz es assets/home.html (decisión #28);
 * aca quedan los permisos, el servicio y el puente `Home`.
 */
class MainActivity : AppCompatActivity() {

    companion object {
        private const val GAME = "jp.pokemon.pokemonchampions"
        private const val READY_TIMEOUT_MS = 1500L
        /** La apertura se muestra una vez por proceso, no al volver de Ajustes o del juego. */
        private var introShown = false
    }

    private lateinit var web: WebView
    private var pageReady = false
    @Volatile private var intro = false
    private var insetsJs = ""

    private val projection = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK && result.data != null) {
            startOverlay(result.resultCode, result.data!!)
            if (!openGame()) moveTaskToBack(true)
        } else {
            js("window.notice(${JSONObject.quote(
                "Sin permiso para leer la pantalla, el HUD no puede reconocer al rival. " +
                    "Podés intentarlo de nuevo cuando quieras.")})")
        }
    }

    private val notifications = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { refresh() }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)

        intro = savedInstanceState == null && !introShown &&
            Settings.Global.getFloat(contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) > 0f
        introShown = true

        web = WebView(this).apply {
            setBackgroundColor(Color.parseColor("#090E22"))
            overScrollMode = View.OVER_SCROLL_NEVER
            settings.javaScriptEnabled = true
            addJavascriptInterface(Bridge(), "Home")
            // Solo el archivo local: con un puente expuesto, no se navega a ningún otro lado.
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView?, r: WebResourceRequest?) = true
                override fun onPageFinished(v: WebView?, url: String?) { js(insetsJs) }
            }
            loadUrl("file:///android_asset/home.html")
        }
        setContentView(web)

        // Borde a borde: la página recibe los márgenes y pinta detrás de las barras.
        ViewCompat.setOnApplyWindowInsetsListener(web) { _, insets ->
            val b = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            val d = resources.displayMetrics.density
            insetsJs = "window.insets && window.insets(${b.left / d},${b.top / d},${b.right / d},${b.bottom / d})"
            js(insetsJs)
            insets
        }

        holdFirstDraw()
    }

    /** Evita el destello entre la pantalla de carga y la página. Nunca más de 1,5 s. */
    private fun holdFirstDraw() {
        val content = findViewById<View>(android.R.id.content)
        content.viewTreeObserver.addOnPreDrawListener(object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                if (!pageReady) return false
                content.viewTreeObserver.removeOnPreDrawListener(this)
                return true
            }
        })
        content.postDelayed({ pageReady = true; content.invalidate() }, READY_TIMEOUT_MS)
    }

    override fun onResume() {
        super.onResume()
        OverlayService.onStatus = { refresh() }
        refresh()
    }

    override fun onPause() {
        OverlayService.onStatus = null
        super.onPause()
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    private fun js(code: String) {
        if (code.isNotEmpty()) web.evaluateJavascript(code, null)
    }

    private fun refresh() = js("window.refresh && window.refresh()")

    private fun canOverlay() = Settings.canDrawOverlays(this)

    private fun canNotify() = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) ==
        android.content.pm.PackageManager.PERMISSION_GRANTED

    private fun gameIntent() = packageManager.getLaunchIntentForPackage(GAME)

    private fun openGame(): Boolean {
        val i = gameIntent() ?: return false
        return runCatching { startActivity(i) }.isSuccess
    }

    private fun next() {
        when {
            !canOverlay() -> startActivity(
                Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))
            )
            !canNotify() -> notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
            else -> {
                val mgr = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
                projection.launch(mgr.createScreenCaptureIntent())
            }
        }
    }

    private fun startOverlay(code: Int, data: Intent) {
        val i = Intent(this, OverlayService::class.java).apply {
            putExtra(OverlayService.EXTRA_RESULT_CODE, code)
            putExtra(OverlayService.EXTRA_RESULT_DATA, data)
        }
        ContextCompat.startForegroundService(this, i)
    }

    /** Los métodos corren fuera del hilo de UI: lo que toca la interfaz va en runOnUiThread. */
    inner class Bridge {
        @JavascriptInterface fun state(): String = JSONObject()
            .put("overlay", canOverlay())
            .put("notify", canNotify())
            .put("hud", OverlayService.status)
            .put("game", gameIntent() != null)
            .put("intro", intro)
            .toString()

        @JavascriptInterface fun loadTeam(): String = TeamStore(this@MainActivity).load()
        @JavascriptInterface fun loadDex(): String = DataRepository.dex(this@MainActivity).load()
        @JavascriptInterface fun loadMeta(): String = DataRepository.meta(this@MainActivity).load()

        /** Solo con el HUD apagado: si está vivo, su WebView pisaría el cambio al guardar. */
        @JavascriptInterface fun setActiveTeam(id: Int): Boolean {
            if (OverlayService.status != "off") return false
            val store = TeamStore(this@MainActivity)
            return runCatching {
                val o = JSONObject(store.load())
                val teams = o.getJSONArray("teams")
                if ((0 until teams.length()).none { teams.getJSONObject(it).optInt("id") == id }) false
                else { store.save(o.put("activeId", id).toString()); true }
            }.getOrDefault(false)
        }

        @JavascriptInterface fun next() { runOnUiThread { this@MainActivity.next() } }

        @JavascriptInterface fun openGame() {
            runOnUiThread { if (!this@MainActivity.openGame()) moveTaskToBack(true) }
        }

        @JavascriptInterface fun stop() {
            runOnUiThread { stopService(Intent(this@MainActivity, OverlayService::class.java)) }
        }

        @JavascriptInterface fun ready() {
            runOnUiThread {
                intro = false
                pageReady = true
                js(insetsJs)
                findViewById<View>(android.R.id.content).invalidate()
            }
        }
    }
}
