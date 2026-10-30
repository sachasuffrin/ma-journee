package ca.sacha.majournee;

import android.service.dreams.DreamService;

/**
 * Économiseur d'écran : après 15 min sans activité, la télé affiche Ma journée (écran B avant 15 h, C après).
 * Non interactif : la première touche le ferme et la télé revient exactement là où elle en était.
 */
public class Reveur extends DreamService {

    private Afficheur afficheur;

    @Override
    public void onAttachedToWindow() {
        super.onAttachedToWindow();
        setInteractive(false);
        setFullscreen(true);
        setScreenBright(true);
        afficheur = new Afficheur(this);
        setContentView(afficheur.vue);
    }

    @Override
    public void onDreamingStarted() {
        super.onDreamingStarted();
        afficheur.charger(BuildConfig.SERVEUR + "?ou=reveur");
    }

    @Override
    public void onDetachedFromWindow() {
        if (afficheur != null) afficheur.detruire();
        afficheur = null;
        super.onDetachedFromWindow();
    }
}
