from pymilvus import (
    connections, FieldSchema, CollectionSchema,
    DataType, Collection, utility
)

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings

import os



MILVUS_URI = "https://in03-659ee8b62f80260.serverless.aws-eu-central-1.cloud.zilliz.com"
TOKEN = "4a65e0261de943656a40c1fd562b30bd423b4c6a96ee0c3030a11dd05b6e730da418d817c84c97e14382e1c8ed21d27bbb54392f"

connections.connect("default", uri=MILVUS_URI, token=TOKEN)
collection_name = "knowledge_base"
dim = 384  # Dimension of the embedding model

# Check and reset collection if it already exists
check_collection = utility.has_collection(collection_name)
if check_collection:
    utility.drop_collection(collection_name)

fields = [
    FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
    FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=10000),
    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
]
schema = CollectionSchema(fields, description="Knowledge base embeddings")
collection = Collection(name=collection_name, schema=schema)

def process_image(image_path):
    try:
        return pytesseract.image_to_string(Image.open(image_path))
    except Exception:
        return ""

def process_html(html_path):
    try:
        with open(html_path, "r", encoding="utf-8") as f:
            soup = BeautifulSoup(f.read(), "html.parser")
            return soup.get_text(separator="\n")
    except Exception:
        return ""


def process_folder(folder_path):
    documents = []
    for sub_folder in os.listdir(folder_path):
        sub_folder_path = os.path.join(folder_path, sub_folder)
        if not os.path.isdir(sub_folder_path):
            continue

        aggregated_content = []
        for root, _, files in os.walk(sub_folder_path):
            for file in files:
                file_path = os.path.join(root, file)
                if file.endswith(".md") or file.endswith(".txt"):
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                        if content:
                            aggregated_content.append(content)
                elif file.endswith((".jpg", ".png", ".jpeg")):
                    content = process_image(file_path)  # OCR for images
                    if content:
                        aggregated_content.append(content)
                elif file.endswith(".html"):
                    content = process_html(file_path)  # Extract text from HTML
                    if content:
                        aggregated_content.append(content)

        # Combine all content in the folder
        if aggregated_content:
            combined_content = "\n".join(aggregated_content)
            documents.append(Document(page_content=combined_content, metadata={"source": sub_folder}))
    return documents

documents = process_folder("./zomato_technology")
splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=100)
chunks = splitter.split_documents(documents)

embedding_model = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
contents = [chunk.page_content for chunk in chunks]
embeddings = embedding_model.embed_documents(contents)

collection.insert([contents, embeddings])
collection.flush()

# Create an index for efficient vector search
index_params = {"index_type": "AUTOINDEX", "metric_type": "IP", "params": {}}
collection.create_index("embedding", index_params)
collection.load()
