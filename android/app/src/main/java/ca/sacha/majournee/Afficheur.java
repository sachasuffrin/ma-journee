package ca.sacha.majournee;

import android.content.Context;
import android.graphics.Color;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;

/**
 * La page Ma journée en plein écran, partagée par l'appli (MainActivity) et l'économiseur d'écran (Reveur) :
 * une WebView sans interaction et, si le serveur ne répond pas, un message et un nouvel essai toutes les 30 s.
 */
final class Afficheur {

    private static final long REESSAI_MS = 30_000;

    final FrameLayout vue;
    private final WebView web;
    private final TextView message;
    private final Handler minuteur = new Handler(Looper.getMainLooper());
    private final Runnable reessai = this::recharger;
    private String adresse;
    private boolean enErreur;

    Afficheur(Context contexte) {
        vue = new FrameLayout(contexte);
        vue.setBackgroundColor(Color.BLACK);

        web = new WebView(contexte);
        web.setBackgroundColor(Color.BLACK);
        web.setFocusable(false);
        web.setVerticalScrollBarEnabled(false);
        web.setHorizontalScrollBarEnabled(false);
        web.clearCache(true);       // toujours la dernière version de la page du serveur
        WebSettings r = web.getSettings();
        r.setJavaScriptEnabled(true);
        r.setDomStorageEnabled(false);
        r.setSupportZoom(false);
        r.setAllowFileAccess(false);
        r.setAllowContentAccess(false);
        // La page est dessinée en 1280×720 (meta viewport width=1280) : la WebView l'ajuste à l'écran,
        // sans tenir compte de la taille de texte réglée sur la télé.
        r.setUseWideViewPort(true);
        r.setLoadWithOverviewMode(true);
        r.setTextZoom(100);
        web.setWebViewClient(new Client());
        vue.addView(web, new FrameLayout.LayoutParams(-1, -1));

        message = new TextView(contexte);
        message.setTextColor(Color.rgb(0xA3, 0xA9, 0xB5));
        message.setTextSize(22);
        message.setGravity(Gravity.CENTER);
        message.setLineSpacing(0, 1.3f);
        message.setVisibility(View.GONE);
        vue.addView(message, new FrameLayout.LayoutParams(-1, -1));
    }

    void charger(String adresse) {
        this.adresse = adresse;
        recharger();
    }

    private void recharger() {
        minuteur.removeCallbacks(reessai);
        enErreur = false;
        web.loadUrl(adresse);
    }

    private void afficherErreur() {
        enErreur = true;
        web.setVisibility(View.INVISIBLE);
        message.setText(R.string.injoignable);
        message.setVisibility(View.VISIBLE);
        minuteur.removeCallbacks(reessai);
        minuteur.postDelayed(reessai, REESSAI_MS);
    }

    void detruire() {
        minuteur.removeCallbacks(reessai);
        web.destroy();
    }

    private final class Client extends WebViewClient {
        @Override
        public void onReceivedError(WebView v, WebResourceRequest demande, WebResourceError erreur) {
            if (demande.isForMainFrame()) afficherErreur();
        }

        @Override
        public void onReceivedHttpError(WebView v, WebResourceRequest demande, WebResourceResponse reponse) {
            if (demande.isForMainFrame() && reponse.getStatusCode() >= 500) afficherErreur();
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            if (!enErreur) {
                message.setVisibility(View.GONE);
                web.setVisibility(View.VISIBLE);
            }
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest demande) {
            return true;            // la page n'a aucun lien : rien ne quitte Ma journée
        }
    }
}
