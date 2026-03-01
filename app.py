import streamlit as st
import pandas as pd
import plotly.express as px
import unicodedata
import re
from textblob import TextBlob
from textblob_fr import PatternTagger, PatternAnalyzer

# --- 1. CONFIGURATION & BRANDING ICS ---
st.set_page_config(page_title="ICS | Pilotage", page_icon="📊", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
    <style>
    /* Charte couleurs institutionnelles (DSFR) */
    :root {
        --bleu-france: #000091;
        --gris-fond: #F6F6F6;
    }
    
    .stApp { background-color: var(--gris-fond); }
    h1, h2, h3 { color: var(--bleu-france) !important; font-family: 'Helvetica Neue', Arial, sans-serif; }
    
    /* Logo et Header */
    .brand-header {
        display: flex; align-items: center; gap: 20px; padding: 20px 0; border-bottom: 2px solid #E5E5E5; margin-bottom: 30px;
    }
    .brand-logo-svg { width: 45px; height: 45px; fill: var(--bleu-france); }
    .brand-title-wrapper { display: flex; flex-direction: column; }
    .brand-title { margin: 0; color: var(--bleu-france); font-size: 2.2rem; font-weight: 800; letter-spacing: -1px; line-height: 1.1; }
    .brand-subtitle { margin: 0; color: #666666; font-size: 1.05rem; font-weight: 500;}
    
    /* KPI Cards */
    .kpi-container {
        display: flex; gap: 15px; justify-content: space-between; margin-bottom: 30px;
    }
    .kpi-card {
        background-color: white; border-radius: 8px; padding: 20px; flex: 1;
        box-shadow: 0 2px 8px rgba(0,0,0,0.04); border-top: 4px solid var(--bleu-france);
        display: flex; flex-direction: column; justify-content: space-between;
    }
    .kpi-title { font-size: 0.95rem; color: #666; font-weight: 600; margin-bottom: 10px; display: flex; align-items: center; justify-content: space-between;}
    .kpi-tooltip { cursor: help; color: #999; font-size: 0.8rem; }
    .kpi-value { font-size: 2.2rem; font-weight: 700; color: #111; margin-bottom: 10px; line-height: 1;}
    .kpi-interpretation { font-size: 0.85rem; font-weight: 600; padding: 4px 8px; border-radius: 4px; display: inline-block; width: fit-content; margin-bottom: 5px;}
    .kpi-desc { font-size: 0.8rem; color: #777; margin-top: auto;}
    
    /* Badges d'interprétation */
    .badge-favorable { background-color: #e3f2fd; color: #0d47a1; }
    .badge-alerte { background-color: #fff3e0; color: #e65100; }
    .badge-critique { background-color: #ffebee; color: #c62828; }
    </style>
""", unsafe_allow_html=True)

st.markdown("""
    <div class="brand-header">
        <svg class="brand-logo-svg" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
            <path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-7 9h-2V7h-2v5H6v2h2v5h2v-5h2v-2zM16 7h-2v10h2V7z"/>
        </svg>
        <div class="brand-title-wrapper">
            <h1 class="brand-title">IndiceConfiance Santé (ICS)</h1>
            <p class="brand-subtitle">La donnée patient pour éclairer vos décisions stratégiques.</p>
        </div>
    </div>
""", unsafe_allow_html=True)

# --- 2. DATA ENGINE ---
@st.cache_data(ttl=43200, show_spinner=False)
def fetch_and_process_data():
    sheet_id = "1YygDogr3l7hzwqaSNAROs3M7YmHmGKiovGjqYCcmiWU"
    gid = "1489890092"
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    
    try:
        df = pd.read_csv(url)
    except Exception as e:
        return pd.DataFrame(), f"Erreur de connexion : {e}"
        
    df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_').str.replace('é', 'e').str.replace('è', 'e')

    def create_hospital_key(name):
        if pd.isna(name): return "inconnu"
        name = unicodedata.normalize('NFKD', str(name).lower()).encode('ASCII', 'ignore').decode('utf-8')
        return re.sub(r'\s+', '_', re.sub(r'[^a-z0-9\s]', '', name).strip())

    df['hospital_key'] = df['hopital'].apply(create_hospital_key)
    df['date_parsed'] = pd.to_datetime(df['date'], errors='coerce', dayfirst=True)
    df = df.dropna(subset=['date_parsed', 'commentaire'])
    
    df['annee'] = df['date_parsed'].dt.year
    df['mois_annee'] = df['date_parsed'].dt.to_period('M').astype(str)
    df['longueur_avis'] = df['commentaire'].apply(lambda x: len(str(x).split()))

    def get_sentiment(text):
        blob = TextBlob(str(text), pos_tagger=PatternTagger(), analyzer=PatternAnalyzer())
        polarity = blob.sentiment[0]
        if polarity > 0.1: return "Positif"
        elif polarity < -0.05: return "Négatif"
        return "Neutre"

    df['sentiment'] = df['commentaire'].apply(get_sentiment)

    categories = {
        "Attente & Délais": ["attente", "heure", "retard", "long", "patienter", "urgences", "rdv"],
        "Prise en charge & Douleur": ["douleur", "mal", "pire", "brutal", "atroce", "détartrage", "doux", "rassurant"],
        "Accueil & Secrétariat": ["accueil", "secrétaire", "téléphone", "aimable", "désagréable", "joignable", "standard"],
        "Locaux & Hygiène": ["sale", "hygiène", "chambre", "ménage", "vétuste", "propre", "locaux", "odeur"]
    }

    for cat, keywords in categories.items():
        pattern = '|'.join(keywords)
        df[cat] = df['commentaire'].str.lower().str.contains(pattern, na=False)
        
    return df, list(categories.keys())

with st.spinner("🔄 Synchronisation sécurisée avec la base de données..."):
    df, categories = fetch_and_process_data()

if df.empty:
    st.error("Impossible de charger les données.")
    st.stop()

# --- 3. SIDEBAR ---
with st.sidebar:
    st.markdown("### 🎛️ Filtres Stratégiques")
    hopitaux_list = sorted(df['hopital'].dropna().unique())
    selected_hopital = st.selectbox("Sélection de l'établissement :", ["-- Vue Nationale --"] + hopitaux_list)
    st.divider()
    st.info("💡 **Gouvernance des données :**\nIndicateurs mis à jour dynamiquement garantissant un pilotage en temps réel.")

# --- 4. FILTRAGE & CALCULS D'INDICATEURS ---
dff = df[df['hopital'] == selected_hopital].copy() if selected_hopital != "-- Vue Nationale --" else df.copy()
n_avis = len(dff)

if n_avis == 0:
    st.warning("⚠️ Données insuffisantes pour cette sélection.")
    st.stop()

n_pos = len(dff[dff['sentiment'] == 'Positif'])
n_neg = len(dff[dff['sentiment'] == 'Négatif'])
n_neu = len(dff[dff['sentiment'] == 'Neutre'])
score_satisfaction = ((n_pos + (n_neu * 0.5)) / n_avis) * 100
taux_plaintes = (n_neg / n_avis) * 100

current_year = dff['annee'].max()
dff_past = dff[dff['annee'] == (current_year - 1)]
score_current = ((len(dff[dff['annee'] == current_year][dff[dff['annee'] == current_year]['sentiment'] == 'Positif']) + (len(dff[dff['annee'] == current_year][dff[dff['annee'] == current_year]['sentiment'] == 'Neutre']) * 0.5)) / len(dff[dff['annee'] == current_year])) * 100 if len(dff[dff['annee'] == current_year]) > 0 else 0
score_past = ((len(dff_past[dff_past['sentiment'] == 'Positif']) + (len(dff_past[dff_past['sentiment'] == 'Neutre']) * 0.5)) / len(dff_past)) * 100 if len(dff_past) > 0 else 0
delta_score = score_current - score_past if len(dff_past) > 0 else None

if n_avis > 100: vol_badge, vol_text = "badge-favorable", "Échantillon représentatif"
elif n_avis > 30: vol_badge, vol_text = "badge-alerte", "Échantillon correct"
else: vol_badge, vol_text = "badge-critique", "Échantillon faible (prudence)"

if score_satisfaction >= 75: sco_badge, sco_text = "badge-favorable", "🟢 Excellence perçue"
elif score_satisfaction >= 50: sco_badge, sco_text = "badge-alerte", "🟡 Axe d'amélioration"
else: sco_badge, sco_text = "badge-critique", "🔴 Risque d'image avéré"

if taux_plaintes < 10: pla_badge, pla_text = "badge-favorable", "🟢 Climat apaisé"
elif taux_plaintes < 25: pla_badge, pla_text = "badge-alerte", "🟡 Frictions modérées"
else: pla_badge, pla_text = "badge-critique", "🔴 Urgence managériale"

# --- 5. INTERFACE UTILISATEUR ---
st.header(selected_hopital if selected_hopital != "-- Vue Nationale --" else "Vue Globale Nationale")

tab1, tab2, tab3 = st.tabs(["🎯 Synthèse Direction", "📈 Tableaux de Bord", "💬 Registre des Preuves"])

with tab1:
    st.markdown(f"""
        <div class="kpi-container">
            <div class="kpi-card">
                <div class="kpi-title">Volume de Retours <span class="kpi-tooltip" title="Nombre total d'avis collectés et analysés pour cet établissement.">ℹ️</span></div>
                <div class="kpi-value">{n_avis:,}</div>
                <div class="kpi-interpretation {vol_badge}">{vol_text}</div>
                <div class="kpi-desc">Base de calcul statistique actuelle.</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Indice de Confiance <span class="kpi-tooltip" title="Score sur 100 calculé en pondérant les avis positifs (1) et neutres (0.5).">ℹ️</span></div>
                <div class="kpi-value">{score_satisfaction:.1f} <span style="font-size:1rem; color:#888;">/100</span></div>
                <div class="kpi-interpretation {sco_badge}">{sco_text}</div>
                <div class="kpi-desc">{"Baisse de " if delta_score and delta_score < 0 else "Hausse de " if delta_score else "Variation : "}{abs(delta_score):.1f} pts vs N-1 si calculable.</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Taux de Mécontentement <span class="kpi-tooltip" title="Proportion stricte d'avis formulant des plaintes sévères ou insatisfactions claires.">ℹ️</span></div>
                <div class="kpi-value">{taux_plaintes:.1f}%</div>
                <div class="kpi-interpretation {pla_badge}">{pla_text}</div>
                <div class="kpi-desc">Représente {n_neg} usagers insatisfaits.</div>
            </div>
        </div>
    """, unsafe_allow_html=True)
    
    st.divider()
    
    criticite = []
    for cat in categories:
        neg_cat = dff[(dff['sentiment'] == 'Négatif') & (dff[cat] == True)]
        freq = len(neg_cat)
        gravite = neg_cat['longueur_avis'].mean() if freq > 0 else 0
        criticite.append({"Catégorie": cat, "Fréquence": freq, "Gravité Moy.": round(gravite, 1), "Score Risque": round(freq * gravite, 1)})
    df_criticite = pd.DataFrame(criticite).sort_values(by="Score Risque", ascending=False)

    col_risk, col_force = st.columns(2)
    with col_risk:
        st.markdown("### 🔴 Diagnostic des Vulnérabilités")
        top_risk = df_criticite.iloc[0]
        if top_risk['Score Risque'] > 0:
            st.error(f"**Action prioritaire requise : {top_risk['Catégorie']}**")
            st.caption(f"Justification : Impact mesuré sur {int(top_risk['Fréquence'])} usagers en souffrance (Gravité : {top_risk['Gravité Moy.']} mots/plainte).")
            preuve = dff[(dff['sentiment'] == 'Négatif') & (dff[top_risk['Catégorie']] == True)].sort_values('longueur_avis', ascending=False).head(1)
            if not preuve.empty: st.markdown(f"> *\"{preuve.iloc[0]['commentaire'][:250]}...\"*")
        else: st.success("Aucune vulnérabilité opérationnelle critique détectée.")

    with col_force:
        st.markdown("### 🟢 Leviers de Valorisation")
        forces = [{"Cat": c, "Vol": len(dff[(dff['sentiment'] == 'Positif') & (dff[c] == True)])} for c in categories]
        top_force = sorted(forces, key=lambda x: x["Vol"], reverse=True)[0]
        if top_force["Vol"] > 0:
            st.success(f"**Pôle d'excellence perçu : {top_force['Cat']}**")
            st.caption(f"Justification : Facteur de satisfaction majeur pour {top_force['Vol']} usagers.")
            preuve_pos = dff[(dff['sentiment'] == 'Positif') & (dff[top_force['Cat']] == True)].tail(1)
            if not preuve_pos.empty: st.markdown(f"> *\"{preuve_pos.iloc[0]['commentaire'][:250]}...\"*")
        else: st.info("Aucun levier d'excellence statistiquement significatif.")

with tab2:
    st.markdown("### Cartographie des Données")
    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown("**Répartition des Sentiments**")
        fig_donut = px.pie(dff, names='sentiment', hole=0.5, color='sentiment', color_discrete_map={'Positif':'#1F8D49', 'Négatif':'#E1000F', 'Neutre':'#666666'})
        fig_donut.update_layout(margin=dict(t=0, b=0, l=0, r=0))
        st.plotly_chart(fig_donut, use_container_width=True)
    with c2:
        st.markdown("**Évolution Temporelle (Annuelle)**")
        dff_trend = dff.groupby(['annee', 'sentiment']).size().reset_index(name='Volume')
        fig_trend = px.area(dff_trend, x='annee', y='Volume', color='sentiment', color_discrete_map={'Positif':'#1F8D49', 'Négatif':'#E1000F', 'Neutre':'#666666'})
        fig_trend.update_layout(margin=dict(t=0, b=0, l=0, r=0), xaxis_title="")
        st.plotly_chart(fig_trend, use_container_width=True)
        
    st.markdown("**Matrice de Criticité par Thématique**")
    fig_bar = px.bar(df_criticite, x='Score Risque', y='Catégorie', orientation='h', color='Score Risque', color_continuous_scale='Reds', text='Fréquence')
    fig_bar.update_traces(texttemplate='Plaintes: %{text}')
    st.plotly_chart(fig_bar, use_container_width=True)

with tab3:
    st.markdown("### Explorateur de Verbatims")
    filtre = st.radio("Filtre de sentiment :", ['Tous', 'Négatif', 'Positif', 'Neutre'], horizontal=True)
    df_show = dff.copy() if filtre == 'Tous' else dff[dff['sentiment'] == filtre]
    
    for _, row in df_show.sort_values('date_parsed', ascending=False).head(10).iterrows():
        st.markdown(f"**{'🔴' if row['sentiment'] == 'Négatif' else '🟢' if row['sentiment'] == 'Positif' else '⚪'} {row['date_parsed'].date()}**")
        st.markdown(f"> {row['commentaire']}")
        st.divider()
