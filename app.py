import streamlit as st
import json
import os
import requests
from google import genai
from PIL import Image

# ページの初期設定
st.set_page_config(page_title="レシピス", layout="centered")

# --- 環境変数の読み込み ---
if os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as f:
        for line in f:
            if "==" in line: continue
            if "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# クライアント初期化
try:
    client = genai.Client()
    gemini_available = True
except:
    gemini_available = False

# --- Supabase API連携関数 ---
def supabase_headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

def init_db():
    # Supabase側でテーブルが自動作成されない場合、API経由でデータを1件投げてみることで
    # 初回接続テストを兼ねます（本来はSQLを実行しますが、Streamlit側から簡易的に行います）
    pass

def run_select_all():
    url = f"{SUPABASE_URL}/rest/v1/recipes?select=*"
    res = requests.get(url, headers=supabase_headers())
    if res.status_code == 200:
        return res.json()
    # テーブルがない場合は空リストを返す
    return []

def run_insert(data):
    url = f"{SUPABASE_URL}/rest/v1/recipes"
    requests.post(url, headers=supabase_headers(), json=data)

def run_update(recipe_id, data):
    url = f"{SUPABASE_URL}/rest/v1/recipes?id=eq.{recipe_id}"
    requests.patch(url, headers=supabase_headers(), json=data)

def run_delete(recipe_id):
    url = f"{SUPABASE_URL}/rest/v1/recipes?id=eq.{recipe_id}"
    requests.delete(url, headers=supabase_headers())

# 全カテゴリタグを重複なく取得
def get_all_tags(rows):
    all_tags = set()
    for row in rows:
        cats = row.get("categories")
        if cats:
            try:
                tags = json.loads(cats) if isinstance(cats, str) else cats
                for t in tags: all_tags.add(t)
            except: pass
    return sorted(list(all_tags))

# --- アプリの処理 ---
st.title("🍳 レシピス (Cloud)")

# Supabaseの接続確認
if not SUPABASE_URL or not SUPABASE_KEY:
    st.error("⚠️ SupabaseのURLまたはKEYが設定されていません。.envファイルを確認してください。")
    st.stop()

# データの取得
try:
    rows = run_select_all()
except Exception as e:
    st.error(f"データベース接続エラー。Supabase側で「recipes」テーブルを作成してください。")
    st.stop()

tab1, tab2 = st.tabs(["📋 レシピ一覧・検索", "➕ 新しいレシピを登録"])

if "form_title" not in st.session_state: st.session_state.form_title = ""
if "form_ingredients" not in st.session_state: st.session_state.form_ingredients = ""
if "form_instructions" not in st.session_state: st.session_state.form_instructions = ""
if "form_notes" not in st.session_state: st.session_state.form_notes = ""
if "selected_tag" not in st.session_state: st.session_state.selected_tag = "すべて"
if "edit_recipe_id" not in st.session_state: st.session_state.edit_recipe_id = None

# --- タブ2：新しいレシピを登録 ---
with tab2:
    st.header("新しいレシピの登録")
    st.subheader("🤖 AIで自動入力")
    uploaded_file = st.file_uploader("📷 レシピの写真やスクショをアップロード", type=["png", "jpg", "jpeg"])
    recipe_url = st.text_input("🌐 レシピサイトのURL")
    
    if (uploaded_file or recipe_url) and gemini_available:
        if st.button("✨ Geminiにレシピを解析してもらう", key="gemini_btn"):
            with st.spinner("Geminiがレシピをじっくり解析中..."):
                try:
                    prompt = """
                    提示されたデータからレシピ情報を抽出し、以下のJSON形式だけで出力してください。余計な文章は一切含めないでください。
                    {
                        "title": "料理名",
                        "ingredients": "材料一覧（必ず1項目ごとに改行「\\n」を入れてください）",
                        "instructions": "作り方の手順（改行を入れて分かりやすく記載してください）",
                        "notes": "備考・コツ・メモ"
                    }
                    """
                    if uploaded_file:
                        image = Image.open(uploaded_file)
                        response = client.models.generate_content(model='gemini-2.5-flash', contents=[image, prompt])
                    else:
                        response = client.models.generate_content(model='gemini-2.5-flash', contents=[f"URL: {recipe_url}\n\n{prompt}"])
                    
                    res_text = response.text.strip()
                    start_idx = res_text.find("{")
                    end_idx = res_text.rfind("}")
                    if start_idx != -1 and end_idx != -1:
                        res_text = res_text[start_idx:end_idx+1]
                        
                    data = json.loads(res_text)
                    st.session_state.form_title = data.get("title", "")
                    st.session_state.form_ingredients = data.get("ingredients", "")
                    st.session_state.form_instructions = data.get("instructions", "")
                    st.session_state.form_notes = data.get("notes", "")
                    st.success("🤖 解析完了！下のフォームで確認して保存してください。")
                except Exception as e:
                    st.error(f"解析エラー: {e}")

    st.markdown("---")
    with st.form("recipe_form", clear_on_submit=True):
        new_title = st.text_input("料理名", value=st.session_state.form_title)
        new_ingredients = st.text_area("材料（※1つずつ改行）", value=st.session_state.form_ingredients, height=150)
        new_instructions = st.text_area("作り方の手順", value=st.session_state.form_instructions, height=150)
        new_notes = st.text_area("💡 備考・メモ（空欄でもOK）", value=st.session_state.form_notes, height=80)
        cat_input = st.text_input("カテゴリタグ（カンマ区切り）")
        
        if st.form_submit_button("この内容でレシピを正式保存する") and new_title:
            cat_list = [c.strip() for c in cat_input.split(",") if c.strip()]
            run_insert({
                "title": new_title,
                "ingredients": new_ingredients,
                "instructions": new_instructions,
                "categories": json.dumps(cat_list, ensure_ascii=False),
                "notes": new_notes
            })
            st.success(f"「{new_title}」をクラウドに保存しました！")
            st.session_state.form_title = st.session_state.form_ingredients = st.session_state.form_instructions = st.session_state.form_notes = ""
            st.rerun()

# --- タブ1：レシピ一覧・検索・ピン留め ---
with tab1:
    if st.session_state.edit_recipe_id is not None:
        st.info("🛠️ レシピの再編集モードに入っています。")
        target = [r for r in rows if r.get("id") == st.session_state.edit_recipe_id]
        if target:
            item = target[0]
            try: e_cats_list = ", ".join(json.loads(item.get("categories", "[]")))
            except: e_cats_list = ""
            
            with st.form("edit_form"):
                u_title = st.text_input("料理名", value=item.get("title"))
                u_ing = st.text_area("材料", value=item.get("ingredients"), height=150)
                u_inst = st.text_area("手順", value=item.get("instructions"), height=150)
                u_notes = st.text_area("💡 備考・メモ", value=item.get("notes"), height=80)
                u_cats = st.text_input("カテゴリタグ", value=e_cats_list)
                
                col_btn1, col_btn2, col_btn3 = st.columns([2, 2, 1])
                with col_btn1:
                    if st.form_submit_button("変更を上書き保存する", type="primary"):
                        u_cats_json = json.dumps([c.strip() for c in u_cats.split(",") if c.strip()], ensure_ascii=False)
                        run_update(st.session_state.edit_recipe_id, {
                            "title": u_title, "ingredients": u_ing, "instructions": u_inst, "categories": u_cats_json, "notes": u_notes
                        })
                        st.session_state.edit_recipe_id = None
                        st.success("変更を保存しました！")
                        st.rerun()
                with col_btn2:
                    if st.form_submit_button("キャンセル"):
                        st.session_state.edit_recipe_id = None
                        st.rerun()
                with col_btn3:
                    if st.form_submit_button("🗑️ 削除"):
                        run_delete(st.session_state.edit_recipe_id)
                        st.session_state.edit_recipe_id = None
                        st.warning("レシピを削除しました。")
                        st.rerun()
        st.markdown("---")

    # タグ検索
    st.write("🏷️ タグで絞り込み")
    all_tags = get_all_tags(rows)
    tag_cols = st.columns(len(all_tags) + 1)
    with tag_cols[0]:
        if st.button("🌟 すべて", type="primary" if st.session_state.selected_tag == "すべて" else "secondary"):
            st.session_state.selected_tag = "すべて"
            st.rerun()
    for i, tag in enumerate(all_tags):
        with tag_cols[i + 1]:
            if st.button(tag, type="primary" if st.session_state.selected_tag == tag else "secondary"):
                st.session_state.selected_tag = tag
                st.rerun()
                
    if st.session_state.selected_tag != "すべて":
        st.caption(f"現在「**{st.session_state.selected_tag}**」で絞り込み中")
        
    search_keyword = st.text_input("🔍 材料名や料理名、備考のキーワードでフリーワード検索")
    
    # フィルタリング
    filtered_rows = []
    for row in rows:
        title = row.get("title", "") or ""
        ing = row.get("ingredients", "") or ""
        notes = row.get("notes", "") or ""
        cats = row.get("categories", "[]") or "[]"
        
        if st.session_state.selected_tag != "べて" and st.session_state.selected_tag != "すべて":
            try:
                row_tags = json.loads(cats) if isinstance(cats, str) else cats
                if st.session_state.selected_tag not in row_tags: continue
            except: continue
            
        if search_keyword:
            if (search_keyword not in title) and (search_keyword not in ing) and (search_keyword not in notes):
                continue
        filtered_rows.append(row)

    # ピン留め表示
    pinned_recipes = [r for r in filtered_rows if r.get("is_pinned") == 1]
    if pinned_recipes:
        st.subheader("📌 ピン留め中のレシピ")
        if st.button("ピン留めをすべて一括解除する", type="primary"):
            for pr in pinned_recipes:
                run_update(pr.get("id"), {"is_pinned": 0})
            st.rerun()
            
        for pr in pinned_recipes:
            r_id = pr.get("id")
            with st.expander(f"📌 {pr.get('title')}"):
                if st.button("ピン留めを外す", key=f"unpin_{r_id}"):
                    run_update(r_id, {"is_pinned": 0})
                    st.rerun()
                st.write("**【材料】**")
                st.text(pr.get("ingredients"))
                st.write("**【手順】**")
                st.text(pr.get("instructions"))
                if pr.get("notes"): st.info(f"💡 **備考:**\n{pr.get('notes')}")
        st.markdown("---")
        
        # お買い物リスト
        st.subheader("🛒 本日のお買い物リスト")
        all_ingredients, all_seasonings = [], []
        seasoning_keywords = ["塩", "醤油", "しょうゆ", "砂糖", "さとう", "胡椒", "コショウ", "油", "マヨネーズ", "ケチャップ", "みりん", "酒", "酢", "だし", "ソース", "ポン酢", "味噌", "みそ"]
        
        for pr in pinned_recipes:
            ing = pr.get("ingredients")
            if not ing: continue
            for line in ing.split("\n"):
                line = line.strip()
                if not line: continue
                if any(sk in line for sk in seasoning_keywords):
                    name_only = line.split()[0] if line.split() else line
                    if name_only not in all_seasonings: all_seasonings.append(name_only)
                else:
                    all_ingredients.append(line)
        
        st.write("🎒 **メイン食材**")
        for item in all_ingredients:
            st.checkbox(item, key=f"shop_{item}_{all_ingredients.index(item)}")
        st.write("◎ **使用する調味料**")
        for item in all_seasonings: st.write(f"・ {item}")
        st.markdown("---")
        
    # 通常一覧
    st.subheader("🗂️ レシピ一覧")
    display_rows = [r for r in filtered_rows if r.get("is_pinned") != 1]
    if not display_rows:
        st.info("該当するレシピがありません。")
    else:
        for row in display_rows:
            r_id = row.get("id")
            cats = row.get("categories", "[]")
            try: cat_labels = json.loads(cats) if isinstance(cats, str) else cats
            except: cat_labels = []
            cat_str = " ".join([f"[{c}]" for c in cat_labels])
            
            with st.expander(f"🍽️ {row.get('title')}  {cat_str}"):
                col1, col2 = st.columns([1, 1])
                with col1:
                    if st.button("📍 ピン留めする", key=f"pin_{r_id}"):
                        run_update(r_id, {"is_pinned": 1})
                        st.rerun()
                with col2:
                    if st.button("✏️ 編集・削除", key=f"edit_btn_{r_id}"):
                        st.session_state.edit_recipe_id = r_id
                        st.rerun()
                st.write("**【材料】**")
                st.text(row.get("ingredients"))
                st.write("**【手順】**")
                st.text(row.get("instructions"))
                if row.get("notes"): st.info(f"💡 **備考:**\n{row.get('notes')}")