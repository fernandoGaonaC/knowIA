from langchain_text_splitters import RecursiveCharacterTextSplitter

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1200,
    chunk_overlap=200,
    length_function=len,)


def cortadorDocumento(str):
    chunks = text_splitter.split_text(str)
    return chunks