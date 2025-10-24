import os
import re
from flask import Flask, render_template, request, redirect
from PyPDF2 import PdfReader
from openai import OpenAI

# LangChain imports for v1.0+
from langchain_community.vectorstores import FAISS
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_text_splitters import CharacterTextSplitter
from langchain_community.memory import ConversationBufferMemory
from langchain_community.chains import ConversationalRetrievalChain

# Load OpenAI key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
os.environ["OPENAI_API_KEY"] = OPENAI_API_KEY

# Initialize OpenAI client
openai_client = OpenAI(api_key=OPENAI_API_KEY)

# Greetings
start_greeting = "Hello! I'm your document assistant and Essay Evaluator. How can I help you today?"
end_greeting = "It was great assisting you! If you have more questions, feel free to ask. Goodbye!"
way_greeting = "I'm here to help you with your documents and essays. What would you like to do next?"

# Data directory
DATA_DIR = "__data__"
os.makedirs(DATA_DIR, exist_ok=True)

# Flask setup
app = Flask(__name__)

# Globals
vectorstore = None
conversation_chain = None
chat_history = []
rubric_text = ""


# -------------- Utility Functions --------------
def get_pdf_text(pdf_docs):
    text = ""
    for pdf in pdf_docs:
        filename = os.path.join(DATA_DIR, pdf.filename)
        pdf_text = ""
        pdf_reader = PdfReader(pdf)
        for page in pdf_reader.pages:
            content = page.extract_text()
            if content:
                text += content
                pdf_text += content
        with open(filename, "w", encoding="utf-8") as f:
            f.write(pdf_text)
    return text


def get_text_chunks(text):
    text_splitter = CharacterTextSplitter(
        separator="\n",
        chunk_size=1000,
        chunk_overlap=200,
        length_function=len
    )
    return text_splitter.split_text(text)


def get_vectorstore(text_chunks):
    embeddings = OpenAIEmbeddings()
    return FAISS.from_texts(texts=text_chunks, embedding=embeddings)


def get_conversation_chain(vectorstore):
    llm = ChatOpenAI(model="gpt-3.5-turbo")
    memory = ConversationBufferMemory(memory_key="chat_history", return_messages=True)
    return ConversationalRetrievalChain.from_llm(
        llm=llm,
        retriever=vectorstore.as_retriever(),
        memory=memory
    )


def _grade_essay(essay, rubric):
    messages = [
        {"role": "system", "content": f"You are an expert essay grader. Grade the essay based on this rubric: {rubric}"},
        {"role": "user", "content": essay}
    ]
    response = openai_client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=messages,
        temperature=0.4,
        max_tokens=1500
    )
    data = response.choices[0].message.content
    data = re.sub(r'\n', '<br>', data)
    return data


def extract_text_from_pdf(pdf_file):
    pdf_reader = PdfReader(pdf_file)
    text = ''.join(page.extract_text() for page in pdf_reader.pages if page.extract_text())
    return text


# -------------- Routes --------------
@app.route('/')
def home():
    return render_template('new_home.html')


@app.route('/process', methods=['POST'])
def process_documents():
    global vectorstore, conversation_chain
    if 'pdf_docs' not in request.files:
        return redirect(request.url)

    pdf_docs = request.files.getlist('pdf_docs')
    raw_text = get_pdf_text(pdf_docs)
    text_chunks = get_text_chunks(raw_text)
    vectorstore = get_vectorstore(text_chunks)
    conversation_chain = get_conversation_chain(vectorstore)

    return redirect('/chat')


@app.route('/chat', methods=['GET', 'POST'])
def chat():
    global vectorstore, conversation_chain, chat_history
    if conversation_chain is None:
        return redirect('/')

    if request.method == 'POST':
        user_question = request.form['question']
        response = conversation_chain.invoke({"question": user_question})
        chat_history = response["chat_history"]

    return render_template('new_chat.html', chat_history=chat_history)


@app.route('/pdf_chat', methods=['GET', 'POST'])
def pdf_chat():
    return render_template('new_pdf_chat.html')


@app.route('/essay_grade', methods=['GET', 'POST'])
def essay_grade():
    result = None
    text = ""
    global rubric_text

    if request.method == 'POST':
        if request.form.get('essay_rubric', False):
            rubric_text = request.form['essay_rubric']
            return render_template('new_essay_grading.html', rubric_text=rubric_text)

        if len(request.files['file'].filename) > 0:
            pdf_file = request.files['file']
            text = extract_text_from_pdf(pdf_file)
            result = _grade_essay(text, rubric_text)

    return render_template('new_essay_grading.html', result=result, input_text=text)


@app.route('/essay_rubric', methods=['GET', 'POST'])
def essay_rubric():
    return render_template('new_essay_rubric.html')


if __name__ == '__main__':
    app.run(debug=True)
