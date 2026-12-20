# import igraph as ig#非纯py，不适合安装在st cloud
import streamlit as st
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
# import unidecode
from collections import Counter, defaultdict
import pandas as pd
import networkx as nx
from pyvis.network import Network
from streamlit.components.v1 import html #在st中显示
import json





#my utils 
from utils.upload import missing_data_warning
from utils.preprocess import preprocess_text



def generate_network(df, options, stopwords, author_structure, n=10, min_freq=2):
    """
    df 必须包含两列：
    - 'authFullName_s': 字符串，如 'Annick Vignes; Julien Lefournier; Antoine Rieu'
    - 'keyword_s': 字符串，如 'Adjustment strategy; New form of employment'

    MAPPING DICT : author_structure :
    {authFullName_s:'id_authorprimarystructure'}
    
    example:
    {
    "Philippe Lépinard": [
        {
        "authIdHal_s": "philippe-lépinard",
        "authIdHal_i": "5412",
        "labStructName_s": "Institut de Recherche en Gestion",
        "labStructId_i": "1004418"
        }
    ],
    ...
    }    
    
    """

        
    #=======================================1️⃣ texte==========================================
    COL_MAP={
            "authFullName_s":'authors',
             'keywords_s':"mots clés",
             "abstract_s":"résumés"
             }
    
    # 把col中的值变成list

    def clean_authors(x):
        """
        authors列填nan，按；拆成list，要求authors不为“nan”
        """        
        if isinstance(x, str) and x.strip().lower() not in ['nan', 'none', '']:
            return [a.strip() for a in x.split(';') if a.strip()]
        return []  # 返回空 list
    df['authFullName_s'] = df['authFullName_s'].apply(clean_authors)
    
    
    # ##only_irg_authors?筛选df
    # IRG_IDS = {"1004418", "57129"}

    # if only_irg_authors:
    #     df = df[df["authFullName_s"].apply(
    #         lambda author_list: any(
    #             author_structure.get(a, None).split('_')[0] in IRG_IDS
    #             for a in author_list
    #         )
    #     )]


    # ⭐ 筛选options任何一列非空行：
    # st.write(f"len df AVANT filtrage {len(df)}")

    df = df[
    df[options].apply(
            lambda row: any(
                (isinstance(v, str) and v.strip() != '') or pd.notna(v)
                for v in row
            ),
            axis=1
        )
    ]
    # st.write(f"len df APRES filtrage {len(df)}")

    # 清洗options列上的值    
    for opt in options:
        df[opt]=df.apply(lambda row: preprocess_text(text=row[opt], user_stopwords=stopwords, lang=("fr", "en")),
                    axis=1) #nan只返回""

        # df[opt]=df.apply(lambda row: preprocess_text(text=row[opt], user_stopwords=stopwords, lang=row.get("language_s", "fr")),
        #                             axis=1
        # ) #nan只返回""

        df[opt]=df[opt].apply(lambda x: [k.strip() for k in x.split() if k.strip()])


    # 取options上的list中的值，如果是list的话
    df["merged_list"] = df[options].apply(
        lambda row: [item for col in options for item in (row[col] or []) if isinstance(row[col], list)],
        axis=1
    )


    #==============================2️⃣compter les noeuds et lignes==================================
    #  统计每一条“作者–关键词”
    edges = []
    for _, row in df.iterrows():
        authors = row.get('authFullName_s', [])# 防止非list值
        keywords = row.get('merged_list', [])
        if not isinstance(authors, list) or not isinstance(keywords, list):
            continue
        for author in authors:
            for w in keywords:
                edges.append((author.strip(), w.strip()))
                # [(A, mot_a),(A_mot_b),(B, mot_a),...]


    # counter “作者–词”， 频率大于min freq
    edge_weights = Counter(edges)
    edge_weights = {pair: w for pair, w in edge_weights.items() if w >= min_freq}
    #{(A, mot_a):10,
    # (A, mot_b):20, 
    # ...}


    # DETOUR： 把 Counter 的结果转成 {author: [(keyword, weight), ...]}来筛选 top N
    author_keywords = defaultdict(list)
    for (author, keyword), weight in edge_weights.items():
        author_keywords[author].append((keyword, weight))
    # st.info(f"{len(author_keywords.keys())} auteurs, {len(author_keywords.values())} keywords more than {min_freq}!")


    filtered_edges = []
    filtered_edge_weights = {}
    for author, kw_list in author_keywords.items():
        kw_list = sorted(kw_list, key=lambda x: x[1], reverse=True)#按照weight排序
        for k, w in kw_list[:n]:
            filtered_edges.append((author, k))
            filtered_edge_weights[(author, k)] = w

    

    # ######################################################
    # if network_type == "keyword_centered":

    #     generate_keyword_centered_network(
    #         filtered_edge_weights=filtered_edge_weights,
    #         author_structure=author_structure,
    #         clusters_per_row=3
    #     )

    #     return

    # ######################################################




    #==============================构建 NetworkX 图==================================
    # etworkX Graph 重复添加边会覆盖权重
    # 如果你用的是 nx.Graph()（无向图），重复添加同一条边时 weight 会被覆盖。

    # G = nx.Graph()
    # # input de G :{(author, keyword):weight}
    # for (a, k), w in filtered_edge_weights.items():  # ⚠ 用筛选后的权重
    #     G.add_edge(a, k, weight=w)


    G = nx.Graph() # NetworkX.Graph() 是无向图（undirected graph），所以 (a, b) 和 (b, a) 是同一条边。
    for (a, k), w in filtered_edge_weights.items():
        if G.has_edge(a, k):#之后增加w
            G[a][k]['weight'] += w  # 累加
        else:#第一次初始化
            G.add_edge(a, k, weight=w)


    # # 移除孤立节点（没有任何连接）
    # isolated_nodes = list(nx.isolates(G))
    # G.remove_nodes_from(isolated_nodes)

    # ------------------ 创建 PyVis 图 ------------------
    net = Network(
        height="700px",
        width="100%",
        bgcolor="#ffffff",
        font_color="black",
        notebook=False
    )

    net.from_nx(G)


    #=============================设置节点样式 ============================
    # ------------------ 动态归一化 ------------------
    node_freq = Counter()

    # 遍历边，统计每个节点（作者/高频词）的总连接权重
    # freq = 一个节点所有连接边的权重之和
    for i,(u, v, data) in enumerate(G.edges(data=True)):
        
            
        w = data.get("width", 1)# weight!
        node_freq[u] += w
        node_freq[v] += w
        # if i==0:
            # print("\n", u, node_freq[u], v, node_freq[v])
    # print('\n node freq:',node_freq)


    # ------------------ 节点大小动态归一化 ------------------
    # min_size, max_size = 20, 80

    # 若节点词频统计存在：选择所有词频中最小值和最大值
    min_freq_val = min(node_freq.values()) if node_freq else 1
    max_freq_val = max(node_freq.values()) if node_freq else 1
    
    #把节点大小（按频率）映射到15~80之间
    def scale_size(freq, min_freq_val, max_freq_val, min_size=20, max_size=80):
        if max_freq_val == min_freq_val:
            return (min_size + max_size) / 2
        return min_size + (freq - min_freq_val) * (max_size - min_size) / (max_freq_val - min_freq_val)
    
    ## ------------------ 设置作者和关键词节点样式 ------------------
    IRG_IDS = {"1004418", "57129"}   # IRG 的两个 ID

    # -------------- 取出所有作者 --------------
    all_authors = {a for authors in df['authFullName_s'] for a in authors}

    # -------------- 设置节点样式 --------------
    for i, node in enumerate(net.nodes):
        # node_id==authFullName_s OR
        
        node_id = node["id"]
        freq = node_freq.get(node_id, 1)
        scaled = scale_size(freq, min_freq_val, max_freq_val)

        # =============================
        # CASE 1: 关键词节点（不是作者）
        # =============================
        if node_id not in all_authors:
            node["shape"] = "text"
            node["font"] = {"size": scaled, "color": "black"}
            node["title"] = f"Fréquence totale d'utilisation : {freq}"
            # Mot-clé : {node_id} \n 
            continue

        # =============================
        # CASE 2: 作者节点（需要根据机构染色）
        # =============================
        elif node_id in author_structure.keys():
            
            auth_info=author_structure[node_id]
            # if i==0: 
                # print(f'type auth info: {type(auth_info)}')
                
            struct_ids=[info["labStructId_i"] for info in auth_info]
            struct_s=[info["labStructName_s"] for info in auth_info]
            color="red" if any(struct_id in IRG_IDS for struct_id in struct_ids) else "royalblue"
           
        node["shape"] = "text"
        node["font"] = {"size": scaled, "color": color}
        node["title"] = (
            # f"Auteur : {node_id}\n"
            f"Institutions primaires: {','.join(struct_s) if len(struct_s)>1 else struct_s[0]}\n"
            f"Fréquence totale des mots fréquents : {freq}"
        )


    # ------------------ 设置边样式 ------------------
    all_weights = filtered_edge_weights.values()
    # print("\nfiltered_edge_weights:",filtered_edge_weights)
    min_w = min(all_weights) if all_weights else 1
    max_w = max(all_weights) if all_weights else 1

    # 设置边样式
    for edge in net.edges:
        src, dst = edge['from'], edge['to']
        if (src, dst) in filtered_edge_weights:
            w = filtered_edge_weights[(src, dst)]
        elif (dst, src) in filtered_edge_weights:
            w = filtered_edge_weights[(dst, src)]
        else:
            w = 1
            # st.warning(f"Edge {src}<->{dst} : weight not found")
        # st.write(src, dst, w)

        edge['width'] = scale_size(w, min_w, max_w, min_size=2, max_size=20)
        edge['color'] = 'lightgray'
        edge['title'] = f"Cooccurrences : {int(w)}"



    # ------------------ 渲染 ------------------
    net.force_atlas_2based()  # 力导向布局
    net.show_buttons(filter_=['physics'])  # 显示物理参数控制


    # # Streamlit 显示
    # html_code=net.generate_html()
    # html(html_code, height=700)

    # 生成原图 HTML
    html_code = net.generate_html()
    # 你的图例 HTML（绝对定位）
    legend_html = """
    <div style="
        position: absolute;
        top: 20px;
        right: 20px;
        background: rgba(255,255,255,0.9);
        padding: 10px 14px;
        border: 1px solid #ccc;
        border-radius: 6px;
        font-size: 14px;
        z-index: 9999;
    ">
    <span style="color:red;">■</span> Auteurs IRG <br>
    <span style="color:royalblue;">■</span> Autres auteurs<br>
    <span style="color:black;">■</span> Mots-clés<br>
    <span style="color:gray;">■</span> Arêtes
    </div>
    """
    ## auteurs irg  (1004418, 57129)

    
    # 将图例注入 <body> 里面
    html_code = html_code.replace("<body>", "<body>" + legend_html)

    # Streamlit 展示（高度可以调整）
    html(html_code, height=700)


    #===================下载===================
    html_path = "reseau_auteurs_mots.html"
    # 服务器端（Streamlit Cloud 上）文件的存储路径。
    # 临时在服务器上生成并保存 HTML 文件，以便 st.download_button 可以读取它。
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_code)  
    
    # 添加下载按钮
    cols=st.columns([4,1])
    with cols[1]:    
        with open(html_path, "rb") as f:
            st.download_button(
                label="📥 Télécharger le graphique (.html)",
                data=f,
                file_name="reseau_auteurs_mots.html",
                mime="text/html"
            )
        









def generate_shared_keywords_network(
    df,
    options,
    stopwords,
    author_structure,
    min_freq=3,
    k=1
):
    """
    Réseau centré sur les mots partagés.

    Paramètres de filtrage :
    - min_freq : fréquence minimale de cooccurrence
      entre un auteur et un mot.
    - k : nombre minimal d'auteurs distincts associés
      à un mot après le filtrage par fréquence.

    Un auteur peut apparaître dans plusieurs groupes.
    Sa couleur et sa taille restent identiques
    dans l'ensemble du réseau.
    """

    # Éviter de modifier le DataFrame original
    df = df.copy()

    IRG_IDS = {"1004418", "57129"}

    # ==========================================
    # 1. Vérification des paramètres
    # ==========================================

    if not options:
        st.warning(
            "Veuillez sélectionner au moins "
            "un champ textuel."
        )
        return

    if min_freq < 1 or k < 2:
        st.warning(
            "La fréquence minimale doit être >= 1 "
            "et le nombre minimal d'auteurs >= 2."
        )
        return

    # ==========================================
    # 2. Préparation des auteurs
    # ==========================================

    def clean_authors(x):

        if isinstance(x, str):

            if x.strip().lower() in ["nan", "none", ""]:
                return []

            return list(dict.fromkeys(
                a.strip()
                for a in x.split(";")
                if a.strip()
            ))

        elif isinstance(x, list):

            return list(dict.fromkeys(
                a.strip()
                for a in x
                if isinstance(a, str) and a.strip()
            ))

        return []

    df["authFullName_s"] = df["authFullName_s"].apply(
        clean_authors
    )

    # ==========================================
    # 3. Préparation des données textuelles
    # ==========================================

    # Conserver les publications contenant du texte
    df = df[
        df[options].apply(
            lambda row: any(
                isinstance(v, str) and bool(v.strip())
                for v in row
            ),
            axis=1
        )
    ].copy()

    if df.empty:

        st.warning(
            "Aucune publication ne contient "
            "les données textuelles sélectionnées."
        )

        return

    # Nettoyage des champs textuels sélectionnés
    for opt in options:

        df[opt] = df[opt].apply(
            lambda text: preprocess_text(
                text=text,
                user_stopwords=stopwords,
                lang=("fr", "en")
            )
            if isinstance(text, str) and text.strip()
            else ""
        )

        # Transformer les textes en listes de mots
        df[opt] = df[opt].apply(
            lambda x: [
                word.strip()
                for word in x.split()
                if word.strip()
            ]
            if isinstance(x, str)
            else []
        )

    # Fusionner les mots des champs sélectionnés
    df["merged_list"] = df[options].apply(
        lambda row: [
            word
            for col in options
            for word in row[col]
        ],
        axis=1
    )

    # ==========================================
    # 4. Calculer les cooccurrences auteur–mot
    # ==========================================

    edge_weights = Counter()

    for _, row in df.iterrows():

        authors = row["authFullName_s"]
        keywords = row["merged_list"]

        # Fréquence de chaque mot dans la publication
        word_counts = Counter(keywords)

        for author in authors:

            for keyword, count in word_counts.items():

                edge_weights[(author, keyword)] += count

    if not edge_weights:

        st.warning(
            "Aucune cooccurrence auteur–mot détectée."
        )

        return

    # ==========================================
    # 5. Premier filtrage : fréquence minimale
    # ==========================================

    keyword_authors = defaultdict(dict)

    for (author, keyword), weight in edge_weights.items():

        # Conserver uniquement les associations
        # dont la fréquence est >= min_freq
        if weight >= min_freq:

            keyword_authors[keyword][author] = weight

    # ==========================================
    # 6. Deuxième filtrage :
    #    nombre minimal d'auteurs par mot
    # ==========================================

    shared_keywords = {
        keyword: authors
        for keyword, authors in keyword_authors.items()
        if len(authors) >= k
    }

    # Supprimer entièrement les groupes contenant
    # moins de k auteurs après le premier filtrage

    if not shared_keywords:

        st.warning(
            f"Aucun mot associé à au moins {k} auteurs "
            f"avec une fréquence minimale de {min_freq}."
        )

        return

    # # ==========================================
    # # 7. Calculer les fréquences cumulées
    # #    après les deux filtrages
    # # ==========================================

    # author_freq = Counter()
    # keyword_freq = Counter()

    # filtered_edge_weights = {}

    # for keyword, authors in shared_keywords.items():

    #     for author, weight in authors.items():

    #         # Fréquence cumulée de chaque auteur
    #         author_freq[author] += weight

    #         # Fréquence cumulée de chaque mot
    #         keyword_freq[keyword] += weight

    #         # Poids des associations retenues
    #         filtered_edge_weights[
    #             (author, keyword)
    #         ] = weight

    # # ==========================================
    # # 8. Normalisation des tailles des nœuds
    # # ==========================================

    # node_frequencies = (
    #     list(author_freq.values())
    #     + list(keyword_freq.values())
    # )

    # min_freq_val = min(node_frequencies)
    # max_freq_val = max(node_frequencies)

    # def scale_size(
    #     freq,
    #     min_val,
    #     max_val,
    #     min_size=20,
    #     max_size=80
    # ):

    #     if max_val == min_val:

    #         return (min_size + max_size) / 2

    #     return min_size + (
    #         (freq - min_val)
    #         * (max_size - min_size)
    #         / (max_val - min_val)
    #     )

    # # Valeurs minimales et maximales des arêtes
    # all_weights = list(filtered_edge_weights.values())

    # min_w = min(all_weights)
    # max_w = max(all_weights)

    # # ==========================================
    # # 9. Création du réseau PyVis
    # # ==========================================

    # net = Network(
    #     height="700px",
    #     width="100%",
    #     bgcolor="#ffffff",
    #     font_color="black",
    #     notebook=False,
    #     directed=False,
    #     cdn_resources="in_line"
    # )

    # # ==========================================
    # # 10. Construction des groupes en étoile
    # # ==========================================

    # for keyword, authors in shared_keywords.items():

    #     # --------------------------------------
    #     # 10.1. Nœud central : mot partagé
    #     # --------------------------------------

    #     keyword_id = json.dumps(
    #         ["keyword", keyword],
    #         ensure_ascii=False
    #     )

    #     freq = keyword_freq[keyword]

    #     scaled = scale_size(
    #         freq,
    #         min_freq_val,
    #         max_freq_val
    #     )

    #     net.add_node(
    #         keyword_id,
    #         label=keyword,
    #         shape="text",
    #         font={
    #             "size": scaled,
    #             "color": "black"
    #         },
    #         title=(
    #             f"Mot : {keyword}\n"
    #             f"Fréquence totale : {freq}\n"
    #             f"Nombre d'auteurs associés : "
    #             f"{len(authors)}"
    #         )
    #     )

    #     # --------------------------------------
    #     # 10.2. Nœuds auteurs
    #     # --------------------------------------

    #     for author, weight in authors.items():

    #         # Identifiant unique par couple auteur–mot
    #         # Un même auteur peut apparaître
    #         # dans plusieurs groupes

    #         author_id = json.dumps(
    #             ["author", author, keyword],
    #             ensure_ascii=False
    #         )

    #         # Informations institutionnelles
    #         auth_info = (
    #             author_structure.get(author, []) or []
    #         )

    #         struct_ids = [
    #             str(info.get("labStructId_i", ""))
    #             for info in auth_info
    #         ]

    #         struct_s = [
    #             info["labStructName_s"]
    #             for info in auth_info
    #             if info.get("labStructName_s")
    #         ]

    #         # Rouge : auteurs IRG
    #         # Bleu : autres auteurs
    #         color = (
    #             "red"
    #             if any(
    #                 sid in IRG_IDS
    #                 for sid in struct_ids
    #             )
    #             else "royalblue"
    #         )

    #         institutions = (
    #             ", ".join(dict.fromkeys(struct_s))
    #             if struct_s
    #             else "Non renseignée"
    #         )

    #         # Taille selon la fréquence cumulée
    #         # de l'auteur dans le réseau filtré

    #         freq = author_freq[author]

    #         scaled = scale_size(
    #             freq,
    #             min_freq_val,
    #             max_freq_val
    #         )

    #         net.add_node(
    #             author_id,
    #             label=author,
    #             shape="text",
    #             font={
    #                 "size": scaled,
    #                 "color": color
    #             },
    #             title=(
    #                 f"Auteur : {author}\n"
    #                 f"Institutions primaires : "
    #                 f"{institutions}\n"
    #                 f"Fréquence totale des mots retenus : "
    #                 f"{freq}\n"
    #                 f"Mot associé : {keyword}\n"
    #                 f"Fréquence d'utilisation de ce mot : "
    #                 f"{weight}"
    #             )
    #         )

    #         # ----------------------------------
    #         # 10.3. Arêtes auteur–mot
    #         # ----------------------------------

    #         edge_width = scale_size(
    #             weight,
    #             min_w,
    #             max_w,
    #             min_size=2,
    #             max_size=20
    #         )

    #         net.add_edge(
    #             keyword_id,
    #             author_id,
    #             weight=weight,
    #             width=edge_width,
    #             color="lightgray",
    #             title=f"Cooccurrences : {int(weight)}"
    #         )

    # # ==========================================
    # # 11. Disposition dynamique du réseau
    # # ==========================================

    # net.force_atlas_2based()
    # net.show_buttons(filter_=["physics"])
    # # net.show_buttons(filter=["physics"])

    # # ==========================================
    # # 12. Génération du HTML
    # # ==========================================

    # html_code = net.generate_html()

    # # ==========================================
    # # 13. Ajouter la légende
    # # ==========================================

    # legend_html = f"""
    # <div style="
    #     position: absolute;
    #     top: 20px;
    #     right: 20px;
    #     background: rgba(255,255,255,0.95);
    #     padding: 10px 14px;
    #     border: 1px solid #ccc;
    #     border-radius: 6px;
    #     font-size: 14px;
    #     z-index: 9999;
    # ">

    #     <b>Réseau des mots partagés</b><br>

    #     <span style="color:red;">■</span>
    #     Auteurs IRG<br>

    #     <span style="color:royalblue;">■</span>
    #     Autres auteurs<br>

    #     <span style="color:black;">■</span>
    #     Mots partagés<br>

    #     <span style="color:gray;">■</span>
    #     Arêtes pondérées<br>

    #     <hr style="margin: 6px 0;">

    #     Fréquence minimale : {min_freq}<br>
    #     Nombre minimal d'auteurs : {k}<br>

    #     <small>
    #         Un auteur peut apparaître
    #         dans plusieurs groupes.
    #     </small>

    # </div>
    # """

    # html_code = html_code.replace(
    #     "<body>",
    #     "<body>" + legend_html
    # )

    # # ==========================================
    # # 14. Statistiques descriptives
    # # ==========================================

    # col1, col2, col3, col4 = st.columns(4)

    # col1.metric(
    #     "Mots partagés",
    #     len(shared_keywords)
    # )

    # col2.metric(
    #     "Auteurs distincts",
    #     len(author_freq)
    # )

    # col3.metric(
    #     "Nœuds",
    #     len(net.nodes)
    # )

    # col4.metric(
    #     "Arêtes",
    #     len(net.edges)
    # )

    # # ==========================================
    # # 15. Affichage du réseau
    # # ==========================================

    # html(
    #     html_code,
    #     height=700,
    #     scrolling=False
    # )

    # # ==========================================
    # # 16. Téléchargement du réseau
    # # ==========================================

    # cols = st.columns([4, 1])

    # with cols[1]:

    #     st.download_button(
    #         label="📥 Télécharger le graphique (.html)",
    #         data=html_code.encode("utf-8"),
    #         file_name=(
    #             f"reseau_mots_partages_"
    #             f"freq{min_freq}_k{k}.html"
    #         ),
    #         mime="text/html",
    #         key="download_shared_keywords_network"
    #     )














    # ==================================================
    # 7. Calculer les fréquences après filtrage
    # ==================================================

    author_freq = Counter()
    keyword_freq = Counter()

    filtered_edge_weights = {}

    for keyword, authors in shared_keywords.items():

        for author, weight in authors.items():

            author_freq[author] += weight
            keyword_freq[keyword] += weight

            filtered_edge_weights[
                (author, keyword)
            ] = weight

    # ==================================================
    # 8. Construction du graphe NetworkX
    # ==================================================

    G = nx.Graph()

    for keyword, authors in shared_keywords.items():

        # Identifiant unique du mot
        keyword_id = json.dumps(
            ["keyword", keyword],
            ensure_ascii=False
        )

        G.add_node(
            keyword_id,
            label=keyword,
            node_type="keyword"
        )

        for author, weight in authors.items():

            # Identifiant unique pour chaque couple
            # auteur–mot
            author_id = json.dumps(
                ["author", author, keyword],
                ensure_ascii=False
            )

            G.add_node(
                author_id,
                label=author,
                node_type="author",
                author_name=author,
                associated_keyword=keyword
            )

            G.add_edge(
                author_id,
                keyword_id,
                weight=weight
            )

    # ==================================================
    # 9. Calculer la fréquence de chaque nœud
    # ==================================================

    node_freq = Counter()

    for node_id, data in G.nodes(data=True):

        if data["node_type"] == "author":

            # Fréquence cumulée de l'auteur
            # dans tous les groupes retenus
            author = data["author_name"]

            node_freq[node_id] = author_freq[author]

        else:

            # Fréquence cumulée du mot
            keyword = data["label"]

            node_freq[node_id] = keyword_freq[keyword]

    # # ==================================================
    # # 10. Normalisation dynamique
    # # ==================================================

    # min_freq_val = (
    #     min(node_freq.values()) if node_freq else 1
    # )

    # max_freq_val = (
    #     max(node_freq.values()) if node_freq else 1
    # )

    # def scale_size(
    #     freq,
    #     min_freq_val,
    #     max_freq_val,
    #     min_size=20,
    #     max_size=80
    # ):

    #     if max_freq_val == min_freq_val:

    #         return (min_size + max_size) / 2

    #     return min_size + (
    #         (freq - min_freq_val)
    #         * (max_size - min_size)
    #         / (max_freq_val - min_freq_val)
    #     )


    # ==================================================
    # 10. Normalisation dynamique séparée
    #     Auteurs / Mots-clés
    # ==================================================

    # Fréquences cumulées des auteurs
    min_author_freq = (
        min(author_freq.values()) if author_freq else 1
    )

    max_author_freq = (
        max(author_freq.values()) if author_freq else 1
    )

    # Fréquences cumulées des mots-clés
    min_keyword_freq = (
        min(keyword_freq.values()) if keyword_freq else 1
    )

    max_keyword_freq = (
        max(keyword_freq.values()) if keyword_freq else 1
    )

    # Fonction de normalisation
    def scale_size(
        freq,
        min_freq_val,
        max_freq_val,
        min_size=20,
        max_size=80
    ):

        if max_freq_val == min_freq_val:

            return (min_size + max_size) / 2

        return min_size + (
            (freq - min_freq_val)
            * (max_size - min_size)
            / (max_freq_val - min_freq_val)
        )



    # ==================================================
    # 11. Conversion NetworkX vers PyVis
    # ==================================================

    net = Network(
        height="700px",
        width="100%",
        bgcolor="#ffffff",
        font_color="black",
        notebook=False,
        directed=False,
        cdn_resources="in_line"
    )

    net.from_nx(G)

    # # ==================================================
    # # 12. Style des nœuds
    # # ==================================================

    # IRG_IDS = {"1004418", "57129"}

    # # Liste des auteurs
    # all_authors = {
    #     a
    #     for authors in df["authFullName_s"]
    #     for a in authors
    # }

    # for i, node in enumerate(net.nodes):

    #     node_id = node["id"]

    #     # Informations originales du nœud
    #     node_data = G.nodes[node_id]

    #     node_type = node_data["node_type"]

    #     # Fréquence cumulée du nœud
    #     freq = node_freq.get(node_id, 1)

    #     # Normalisation de la taille
    #     scaled = scale_size(
    #         freq,
    #         min_freq_val,
    #         max_freq_val
    #     )

    #     # ==============================================
    #     # CASE 1 : Nœud mot-clé
    #     # ==============================================

    #     if node_type == "keyword":

    #         keyword = node_data["label"]

    #         node["label"] = keyword

    #         node["shape"] = "text"

    #         node["font"] = {
    #             "size": int(round(scaled)),
    #             "color": "black"
    #         }

    #         node["title"] = (
    #             f"Mot-clé : {keyword}\n"
    #             f"Fréquence totale d'utilisation : {freq}\n"
    #             f"Nombre d'auteurs associés : "
    #             f"{len(shared_keywords[keyword])}"
    #         )

    #         continue

    #     # ==============================================
    #     # CASE 2 : Nœud auteur
    #     # ==============================================

    #     elif node_type == "author":

    #         # Récupérer le vrai nom de l'auteur
    #         # et non l'identifiant unique du nœud
    #         author = node_data["author_name"]

    #         keyword = node_data["associated_keyword"]

    #         # Valeurs par défaut
    #         color = "royalblue"

    #         struct_s = []
    #         struct_ids = []

    #         # ------------------------------------------
    #         # Informations institutionnelles
    #         # ------------------------------------------

    #         if author in author_structure:

    #             auth_info = author_structure[author] or []

    #             struct_ids = [
    #                 str(info.get("labStructId_i", "")).strip()
    #                 for info in auth_info
    #             ]

    #             struct_s = [
    #                 str(info["labStructName_s"])
    #                 for info in auth_info
    #                 if info.get("labStructName_s")
    #             ]

    #             # Rouge : IRG
    #             # Bleu : autres auteurs
    #             color = (
    #                 "red"
    #                 if any(
    #                     struct_id in IRG_IDS
    #                     for struct_id in struct_ids
    #                 )
    #                 else "royalblue"
    #             )

    #         # Supprimer les institutions dupliquées
    #         struct_s = list(dict.fromkeys(struct_s))

    #         institutions = (
    #             ", ".join(struct_s)
    #             if struct_s
    #             else "Non renseignée"
    #         )

    #         # ------------------------------------------
    #         # Style du nœud auteur
    #         # ------------------------------------------

    #         node["label"] = author

    #         node["shape"] = "text"

    #         node["font"] = {
    #             "size": int(round(scaled)),
    #             "color": color
    #         }

    #         # Fréquence auteur–mot
    #         weight = filtered_edge_weights.get(
    #             (author, keyword),
    #             1
    #         )

    #         node["title"] = (
    #             f"Auteur : {author}\n"
    #             f"Institutions primaires : "
    #             f"{institutions}\n"
    #             f"Fréquence totale des mots retenus : "
    #             f"{freq}\n"
    #             f"Mot associé : {keyword}\n"
    #             f"Cooccurrences auteur–mot : {weight}"
    #         )


    # ==================================================
    # 12. Style des nœuds
    # ==================================================

    IRG_IDS = {"1004418", "57129"}

    for node in net.nodes:

        node_id = node["id"]

        node_data = G.nodes[node_id]

        node_type = node_data["node_type"]

        freq = node_freq.get(node_id, 1)

        # ==============================================
        # CASE 1 : Nœud mot-clé
        # ==============================================

        if node_type == "keyword":

            keyword = node_data["label"]

            # Fréquence totale du mot-clé
            freq = keyword_freq[keyword]

            # Normalisation parmi les mots-clés
            scaled = scale_size(
                freq,
                min_keyword_freq,
                max_keyword_freq,
                min_size=20,
                max_size=80
            )

            node["label"] = keyword

            node["shape"] = "text"

            node["font"] = {
                "size": int(round(scaled)),
                "color": "black"
            }

            node["title"] = (
                f"Mot-clé : {keyword}\n"
                f"Fréquence totale d'utilisation : {freq}\n"
                f"Nombre d'auteurs associés : "
                f"{len(shared_keywords[keyword])}"
            )

            continue

        # ==============================================
        # CASE 2 : Nœud auteur
        # ==============================================

        elif node_type == "author":

            author = node_data["author_name"]

            keyword = node_data["associated_keyword"]

            # Fréquence cumulée de l'auteur
            # freq = author_freq[author]

            # freq d'occurence du mot clé et d'auteur 
            freq = filtered_edge_weights.get(
                            (author, keyword),
                            1
                        )

            
            # Normalisation parmi les auteurs
            scaled = scale_size(
                freq,
                min_author_freq,
                max_author_freq,
                min_size=20,
                max_size=80
            )

            # Informations institutionnelles
            auth_info = (
                author_structure.get(author, []) or []
            )

            struct_ids = [
                str(info.get("labStructId_i", "")).strip()
                for info in auth_info
            ]

            struct_s = [
                str(info["labStructName_s"])
                for info in auth_info
                if info.get("labStructName_s")
            ]

            # Couleur selon l'appartenance à l'IRG
            color = (
                "red"
                if any(
                    struct_id in IRG_IDS
                    for struct_id in struct_ids
                )
                else "royalblue"
            )

            struct_s = list(dict.fromkeys(struct_s))

            institutions = (
                ", ".join(struct_s)
                if struct_s
                else "Non renseignée"
            )

            # Style du nœud auteur
            node["label"] = author

            node["shape"] = "text"

            node["font"] = {
                "size": int(round(scaled)),
                "color": color
            }

            weight = filtered_edge_weights.get(
                (author, keyword),
                1
            )

            node["title"] = (
                f"Auteur : {author}\n"
                f"Institutions primaires : "
                f"{institutions}\n"
                f"Fréquence totale des mots retenus : "
                f"{freq}\n"
                f"Mot associé : {keyword}\n"
                f"Cooccurrences auteur–mot : {weight}"
            )



    # ==================================================
    # 13. Style des arêtes
    # ==================================================

    all_weights = list(
        filtered_edge_weights.values()
    )

    min_w = min(all_weights) if all_weights else 1
    max_w = max(all_weights) if all_weights else 1

    for edge in net.edges:

        src = edge["from"]
        dst = edge["to"]

        # Identifier l'auteur et le mot
        # indépendamment de l'ordre de l'arête

        if G.nodes[src]["node_type"] == "author":

            author = G.nodes[src]["author_name"]
            keyword = G.nodes[dst]["label"]

        else:

            author = G.nodes[dst]["author_name"]
            keyword = G.nodes[src]["label"]

        # Récupérer le poids original
        w = filtered_edge_weights.get(
            (author, keyword),
            1
        )

        # Épaisseur dynamique
        edge["width"] = scale_size(
            w,
            min_w,
            max_w,
            min_size=2,
            max_size=20
        )

        edge["color"] = "lightgray"

        edge["title"] = (
            f"Cooccurrences : {int(w)}"
        )

    # ==================================================
    # 14. Disposition dynamique
    # ==================================================

    net.force_atlas_2based()

    net.show_buttons(filter_=["physics"])

    # ==================================================
    # 15. Génération du HTML
    # ==================================================

    html_code = net.generate_html()

    # ==================================================
    # 16. Légende
    # ==================================================

    legend_html = f"""
    <div style="
        position: absolute;
        top: 20px;
        right: 20px;
        background: rgba(255,255,255,0.9);
        padding: 10px 14px;
        border: 1px solid #ccc;
        border-radius: 6px;
        font-size: 14px;
        z-index: 9999;
    ">

        <span style="color:red;">■</span>
        Auteurs IRG<br>

        <span style="color:royalblue;">■</span>
        Autres auteurs<br>

        <span style="color:black;">■</span>
        Mots-clés<br>

        <span style="color:gray;">■</span>
        Arêtes<br>

        <hr style="margin:6px 0;">

        Fréquence minimale : {min_freq}<br>

        Nombre minimal d'auteurs : {k}

    </div>
    """

    html_code = html_code.replace(
        "<body>",
        "<body>" + legend_html
    )

    # ==================================================
    # 17. Statistiques descriptives
    # ==================================================

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Mots partagés",
        len(shared_keywords)
    )

    col2.metric(
        "Auteurs distincts",
        len(author_freq)
    )

    col3.metric(
        "Nœuds",
        len(net.nodes)
    )

    col4.metric(
        "Arêtes",
        len(net.edges)
    )

    # ==================================================
    # 18. Affichage Streamlit
    # ==================================================

    html(html_code, height=700)

    # ==================================================
    # 19. Téléchargement
    # ==================================================

    cols = st.columns([4, 1])

    with cols[1]:

        st.download_button(
            label="📥 Télécharger le graphique (.html)",
            data=html_code.encode("utf-8"),
            file_name=(
                f"reseau_mots_partages_"
                f"freq{min_freq}_k{k}.html"
            ),
            mime="text/html",
            key="download_shared_keywords_network"
        )


















