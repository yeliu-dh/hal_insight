import streamlit as st
from streamlit_tags import st_tags
import numpy as np
# import igraph as ig #非纯py，不适合安装在st cloud
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import os
import json


#my utils
from utils.upload import data_uploader, missing_data_warning, load_external_json
from utils.reseau import generate_network, generate_shared_keywords_network

st.set_page_config(page_title="HAL insight", page_icon="🛸",layout="wide")
st.title("🌐Réseau d'occurences ")



 
def load_auth_struct_map(mapping_folder='external_data'):
    import json
    path_json=os.path.join(mapping_folder, "auth_struct_map.json")
    if not os.path.exists(path_json):
        st.warning(f"not the right path!!!\n {path_json}")
    else :
        with open(path_json, 'r', encoding='utf-8') as f:
            data=json.load(f)
    return data
author_structure=load_auth_struct_map()
# st.info(f"load auth_struct_map:{len(author_structure)}!")


# -------------------------------
# 1️⃣ 初始化 Session State
# -------------------------------
if "uploaded_df" not in st.session_state:
    st.session_state.uploaded_df = None
if "started" not in st.session_state:
    st.session_state.started = False

# -------------------------------
# 2️⃣ 检查/上传 CSV
# -------------------------------
st.markdown("<br>", unsafe_allow_html=True)#不容易被 Markdown 渲染压缩掉

data_uploader()# 调用上传器（会自动处理已有/新上传）
st.divider() 

if "uploaded_df" in st.session_state and st.session_state.uploaded_df is not None:
    # 若df存在则视为开始
    st.session_state.started=True
    df = st.session_state.uploaded_df.copy()
    
    
    #=============================================README==========================================#
    st.subheader("📒 README")

    # ---rules---
    st.markdown("""                
        Nous construisons 2 types de réseaux reliant les auteurs aux mots les plus fréquents qu'il utilisent dans les textes au choix (mots-cles, résumé, texte intégral)
        
        1. **Réseau bipartite**
        - Chaque nœud représente soit un auteur, soit un mot-clé.
        - Les nœuds auteurs sont colorés selon leur structure primaire, ceux affiliés à l'IRG sont en rouge, les autres sont en blue.
        - Pour chaque auteur, seuls les **n** mots les plus fréquents sont retenus.
        - Seules les associations auteur–mot dont la fréquence est supérieure ou égale à un seuil minimal sont conservées(**min_freq**). 

                   
        2. **Réseau centré sur les mots partagés**
        - Chaque groupe est organisé autour d’un mot et des auteurs qui l’utilisent.
        - Un même auteur peut apparaître dans plusieurs groupes.
        - Seules les associations auteur–mot dont la fréquence est supérieure ou égale à un seuil minimal sont conservées (**min_freq**).
        - Après ce premier filtrage, seuls les mots associés à au moins **k** auteurs distincts sont représentés. \n

        **Afin d’améliorer la lisibilité du réseau :**
        - L'arête entre un auteur et un mot est **pondéré par la fréquence d'utilisation d'un mot par cet auteur**. 
        - Dans l'annotation des nœuds, on indique: pour l'auteur, sa structure primaire et **le nombre total d'utilisations des mots fréquents**; pour le mot fréquent, **le nombre total d'utilisation par des auteurs**.
     


        """
    )

    # - seules les associations auteur–mot-clé dont la fréquence dépasse un seuil minimal sont conservées ;
    # - pour chaque auteur, seuls les n mots-clés les plus fréquents sont retenus.
        
            
    st.markdown("<br>", unsafe_allow_html=True)

    #=============================================PARAMS==========================================#
    st.subheader("🔢 Modifier les paramètres")
    # ---------------文本范围-------------------
    WC_MAP={"keyword_s":"mots clés",
            "abstract_s":'résumés',
            "full_text":"texte intégral"}
    
    options = st.multiselect(
    "📑 Choisir le texte:",
    options=["keyword_s", "abstract_s","full_text"],
    default=["keyword_s"],  # 默认选择
    format_func=lambda x: WC_MAP[x]#只改变显示
    )
    for col in options:
        missing_data_warning(df, col=col, map=WC_MAP,show_distribution=False)
    st.markdown("<br>", unsafe_allow_html=True)#不容易被 Markdown 渲染压缩掉
    st.write("**[README]** Les textes sélectionnés sont nettoyés :  \n"
            "- suppression des espaces superflus et de la ponctuation,  \n"
            "- suppression des mots grammaticaux courants et de ceux que vous avez ajoutés,  \n"
            "- mise en minuscules,  \n"
            "- lemmatisation.")

    # # --------------- only_irg_authors ------------------
    # only_irg_authors = st.checkbox("Afficher que les auteurs d'IRG ? ", value=False, key="only_irg_authors")
    # st.markdown("<br>", unsafe_allow_html=True)
    
    # ----------------- user stopwords ---------------
    user_stopwords = st_tags(
        label="🗷 Ajouter des mots à ignorer",
        text="Tapez un mot et appuyez sur Entrée",
        value=["management","gestion","marketing", "recherche",'research','study',"social","use","cas"],
        maxtags=50
    )
    st.markdown("<br>", unsafe_allow_html=True)


    # ----------------type de réseau---------------
    network_type = st.radio(
        "Type de visualisation du réseau :",
        options=["global", "keyword_centered"],
        format_func=lambda x: {
            "global": "Réseau bipartite global",
            "keyword_centered": "Réseau centré sur les mots clés"
        }[x],
        horizontal=True
    )

    st.markdown("<br>", unsafe_allow_html=True)

    if network_type=="global":
        # --------------- top N mots pour un auteur ------------------
        n = st.number_input(
            " ⬆️ Top N mots pour un auteur:", 
            min_value=1, max_value=100, value=10, step=1, key="top_n"
        )
        st.markdown("<br>", unsafe_allow_html=True)
        
        # --------------- min_freq ------------------
        min_freq = st.number_input(
            "⬇️​ Fréquence minimale d'occurrence entre un mot et un auteur (>=):", 
            min_value=1, max_value=100, value=3, step=1, key="min_freq"
        )
        
        if "abstract_s" in options: #or "full_text" in options:
            st.info('💡​ Les résumés inclus, la fréquence minimale >= 10 recommendée.')
                    # f'Les textes intégraux inclus, la fréquence minimale >= 50 recommendée.')



    # 设置不同类型rs的默认min_freq和n：
    elif network_type=="keyword_centered":
       
        # --------------- min_freq ------------------
        min_freq = st.number_input(
            "⬇️​ Fréquence minimale d'occurrence entre un mot et un auteur (>=):", 
            min_value=1, max_value=100, value=3, step=1, key="min_freq"
        )
        # ---------------  Nombre minimal K d'auteurs associé à un mot clé ------------------
        k = st.number_input(
            "⬇️ Nombre minimal d'auteurs associé à un mot clé:", 
            min_value=2, max_value=10, value=2, step=1, key="min_author"
        )

    st.markdown("<br>", unsafe_allow_html=True)


    #==========================générer================================
    cols=st.columns([5,1])#wide layout 需要5:1
    with cols[1]:   
        button=st.button("Générer")  
    st.divider()

    if button:    
        with st.spinner("Générer..."):
            st.write(f"💡 Déplacez les mots avec le souri pour une visualisation plus claire.  \n"
                    f"- la taille des textes représente leur fréquence dans le texte,  \n"
                    f"- la largeur de ligne représente leur fréquence.\n"
            )

            if network_type=="global":
                st.markdown(
                    f"<h3 style='text-align: center;'>Réseau d'occurence auteurs-mots clés</h3>",
                    unsafe_allow_html=True
                ) #居中显示大标题
        
                generate_network(df=df.copy(), options=options, stopwords=user_stopwords, author_structure=author_structure, n=n, min_freq=min_freq)


            elif network_type=="keyword_centered":
                st.markdown(
                            f"<h3 style='text-align: center;'>Réseau d'occurence centré sur les mots clés</h3>",
                            unsafe_allow_html=True
                        ) 
                
                generate_shared_keywords_network(
                    df=df.copy(),
                    options=options,
                    stopwords=user_stopwords,
                    author_structure=author_structure,
                    min_freq=min_freq,
                    k=k
                )
