package ca.sacha.majournee;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.WindowManager;

/**
 * L'appli Ma journée, ouverte par Home Assistant ou par sa tuile. Aucune interaction : n'importe quelle touche
 * ramène à l'accueil. Liens directs : majournee://focus (écran A), majournee://matin (B), majournee://soir (C).
 */
public class MainActivity extends Activity {

    private Afficheur afficheur;

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        // L'écran reste allumé tant que Ma journée est affichée ; Home Assistant décide quand éteindre la télé.
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_FULLSCREEN);
        afficheur = new Afficheur(this);
        setContentView(afficheur.vue);
        afficheur.charger(adresse());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);          // un nouveau lien direct (matin → soir…) change le mode affiché
        afficheur.charger(adresse());
    }

    /** Le mode vient du lien direct (majournee://soir) ; sans mode, la page choisit selon l'heure. */
    private String adresse() {
        Uri lien = getIntent() == null ? null : getIntent().getData();
        String mode = lien == null ? null : lien.getHost();
        String base = BuildConfig.SERVEUR + "?ou=app";
        if (mode == null || !(mode.equals("focus") || mode.equals("matin") || mode.equals("soir"))) return base;
        return base + "&mode=" + mode;
    }

    /** Toute touche ferme l'appli et revient à l'accueil, sauf le volume. */
    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        switch (e.getKeyCode()) {
            case KeyEvent.KEYCODE_VOLUME_UP:
            case KeyEvent.KEYCODE_VOLUME_DOWN:
            case KeyEvent.KEYCODE_VOLUME_MUTE:
                return super.dispatchKeyEvent(e);
            default:
                if (e.getAction() == KeyEvent.ACTION_UP) quitter();
                return true;
        }
    }

    private void quitter() {
        Intent accueil = new Intent(Intent.ACTION_MAIN)
                .addCategory(Intent.CATEGORY_HOME)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(accueil);
        finish();
    }

    @Override
    protected void onDestroy() {
        if (afficheur != null) afficheur.detruire();
        super.onDestroy();
    }
}
