import os
import json
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_community.vectorstores import Chroma
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate

class GeminiRAG:
    """
    RAG system using Google Gemini embeddings and ChromaDB vector store
    100% FREE within Gemini's generous limits (1500 requests/day)
    """
    
    def __init__(self, dataset_dir=None, persist_dir=None):
        """
        Initialize RAG with Gemini + ChromaDB
        
        Args:
            dataset_dir: Where your task JSON logs are stored (None uses config default)
            persist_dir: Where ChromaDB will persist vectors locally (None uses config default)
        """
        from config import rag_config, EMBEDDING_MODEL
        self.dataset_dir = Path(dataset_dir or rag_config.dataset_dir)
        self.persist_dir = persist_dir or rag_config.chroma_dir
        
        # Check for Gemini API key
        self.api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError(
                "❌ GOOGLE_API_KEY or GEMINI_API_KEY not found!\n"
                "Set it with: export GOOGLE_API_KEY='your-key-here'"
            )
        
        # Initialize Gemini embeddings (FREE!)
        from config import EMBEDDING_MODEL
        print("🔧 Initializing Gemini embeddings...")
        self.embeddings = GoogleGenerativeAIEmbeddings(
            model=EMBEDDING_MODEL,
            google_api_key=self.api_key,
            task_type="retrieval_document"
        )
        
        # Initialize Gemini LLM (FREE!)
        from config import GEMINI_MODEL, agent_config
        print("🔧 Initializing Gemini LLM...")
        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            google_api_key=self.api_key,
            temperature=agent_config.decision_temperature,
            convert_system_message_to_human=True
        )
        
        # Vector store and retriever (initialized later)
        self.vectorstore = None
        self.retriever = None
        
        print("✅ Gemini RAG initialized successfully!")
        print(f"   📁 Dataset directory: {self.dataset_dir}")
        print(f"   💾 Vector store: {self.persist_dir}")
    
    def load_task_documents(self) -> List[Document]:
        """
        Load all task logs from directory structure and convert to LangChain Documents
        
        Expected structure:
        dataset/
            task_name_timestamp/
                metadata.json  (has task, app, status)
                step_00.json   (has action, url, page_title)
                step_01.json
                ...
        """
        print(f"\n📂 Loading task documents from {self.dataset_dir}...")
        
        documents = []
        
        # Find all task directories (contain metadata.json)
        task_dirs = []
        for item in self.dataset_dir.iterdir():
            if item.is_dir() and (item / "metadata.json").exists():
                task_dirs.append(item)
        
        print(f"   Found {len(task_dirs)} task directories")
        
        for task_dir in task_dirs:
            try:
                # Load metadata
                with open(task_dir / "metadata.json", 'r') as f:
                    metadata_data = json.load(f)
                
                task = metadata_data.get("task", "")
                app = metadata_data.get("app", "")
                status = metadata_data.get("status", "")
                started_at = metadata_data.get("started_at", "")
                
                steps = metadata_data.get("steps")
                if not steps:
                    # Load all step files as fallback
                    step_files = sorted(task_dir.glob("step_*.json"))
                    
                    if not step_files:
                        print(f"   ⚠️  No steps in {task_dir.name}")
                        continue
                    
                    steps = []
                    for step_file in step_files:
                        try:
                            with open(step_file, 'r') as f:
                                step_data = json.load(f)
                                steps.append(step_data)
                        except Exception as e:
                            print(f"   ⚠️  Error reading {step_file.name}: {e}")
                    
                    if not steps:
                        continue
                
                # Calculate duration (from first to last step)
                try:
                    from datetime import datetime
                    first_time = datetime.fromisoformat(steps[0].get("timestamp", ""))
                    last_time = datetime.fromisoformat(steps[-1].get("timestamp", ""))
                    duration = (last_time - first_time).total_seconds()
                except Exception as e:
                    logger.debug(f"Could not parse timestamps: {e}")
                    duration = 0
                
                # Format task as readable text for embedding
                content = self._format_task_content(task, app, steps, duration)
                
                # Create metadata
                metadata = {
                    "task": task,
                    "app": app,
                    "status": status,
                    "steps_count": len(steps),
                    "duration": duration,
                    "file": task_dir.name,
                    "timestamp": started_at
                }
                
                # Create LangChain Document
                doc = Document(
                    page_content=content,
                    metadata=metadata
                )
                
                documents.append(doc)
                print(f"   ✅ Loaded: {task[:60]}... ({len(steps)} steps)")
                
            except Exception as e:
                print(f"   ⚠️  Skipping {task_dir.name}: {e}")
        
        print(f"✅ Loaded {len(documents)} task workflows")
        return documents
    
    def _format_task_content(self, task: str, app: str, steps: List[Dict], duration: float) -> str:
        """
        Format task data into readable text for embedding
        
        This is what gets embedded and searched!
        Steps are from step_*.json files with structure:
        {
            "step": 0,
            "action": {"thought": ..., "action": ..., "target": ..., "reasoning": ...},
            "url": ...,
            "page_title": ...
        }
        """
        content = f"""
TASK: {task}
APP: {app}
DURATION: {duration:.1f} seconds
STEPS: {len(steps)}

WORKFLOW:
"""
        
        for i, step_data in enumerate(steps, 1):
            action_data = step_data.get("action", {})
            
            thought = action_data.get("thought", "")
            action = action_data.get("action", "")
            target = action_data.get("target", "")
            reasoning = action_data.get("reasoning", "")
            url = step_data.get("url", "")
            page_title = step_data.get("page_title", "")
            
            content += f"""
Step {i}: {action} -> {target}
Page: {page_title}
Thought: {thought}
Reasoning: {reasoning}
"""
        
        return content.strip()
    
    def build_vectorstore(self, force_rebuild=False):
        """
        Build vector store from task documents
        
        Args:
            force_rebuild: If True, rebuild even if vectorstore exists
        """
        if Path(self.persist_dir).exists() and not force_rebuild:
            print(f"⚠️  Vector store already exists at {self.persist_dir}")
            print(f"   Use force_rebuild=True to rebuild, or call load_vectorstore()")
            return
        
        print(f"\n🔨 Building vector store...")
        
        documents = self.load_task_documents()
        
        if not documents:
            print("❌ No successful tasks found!")
            print("   Run some tasks first to build RAG knowledge base.")
            return
        
        print(f"📄 Splitting documents...")
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1500,
            chunk_overlap=200,
            length_function=len,
        )
        
        splits = text_splitter.split_documents(documents)
        print(f"   Created {len(splits)} chunks from {len(documents)} documents")
        
        print(f"🧮 Creating embeddings with Gemini...")
        print(f"   This will make ~{len(splits)} API calls (FREE!)")
        
        self.vectorstore = Chroma.from_documents(
            documents=splits,
            embedding=self.embeddings,
            persist_directory=self.persist_dir,
            collection_name="task_workflows"
        )
        
        print(f"✅ Vector store built and persisted!")
        print(f"   📍 Location: {self.persist_dir}")
        print(f"   📊 Documents: {len(splits)} chunks")
        
        self._create_retriever()
    
    def load_vectorstore(self):
        """
        Load existing vector store from disk
        """
        if not Path(self.persist_dir).exists():
            print(f"❌ No vector store found at {self.persist_dir}")
            print(f"   Run build_vectorstore() first!")
            return False
        
        print(f"📚 Loading vector store from {self.persist_dir}...")
        
        self.vectorstore = Chroma(
            persist_directory=self.persist_dir,
            embedding_function=self.embeddings,
            collection_name="task_workflows"
        )
        
        print(f"✅ Vector store loaded!")
        
        self._create_retriever()
        
        return True
    
    def _create_retriever(self):
        """Create retriever from vectorstore"""
        self.retriever = self.vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": 3}
        )
        print(f"✅ Retriever created (will return top 3 matches)")
    
    def add_new_task(self, task_source: str):
        """
        Add a new task to existing vectorstore
        
        Args:
            task_source: Path to metadata.json or task directory
        """
        if not self.vectorstore:
            print("❌ Vector store not loaded!")
            return
        
        print(f"➕ Adding new task: {task_source}")
        
        try:
            task_path = Path(task_source)
            
            if task_path.is_file():
                metadata_file = task_path
                task_dir = task_path.parent
            else:
                task_dir = task_path
                metadata_file = task_dir / "metadata.json"
            
            if not metadata_file.exists():
                print(f"   ❌ metadata.json not found in {task_dir}")
                return
            
            with open(metadata_file, 'r') as f:
                metadata_data = json.load(f)
            
            if metadata_data.get("status") != "success":
                print(f"   ⚠️  Task not successful, skipping")
                return
            
            task = metadata_data.get("task", "")
            app = metadata_data.get("app", "")
            started_at = metadata_data.get("started_at", "")
            
            steps = metadata_data.get("steps")
            if not steps:
                step_files = sorted(task_dir.glob("step_*.json"))
                
                if not step_files:
                    print(f"   ⚠️  No steps found in {task_dir}")
                    return
                
                steps = []
                for step_file in step_files:
                    with open(step_file, 'r') as f:
                        step_data = json.load(f)
                        steps.append(step_data)
            
            # Calculate duration
            try:
                from datetime import datetime
                first_time = datetime.fromisoformat(steps[0].get("timestamp", ""))
                last_time = datetime.fromisoformat(steps[-1].get("timestamp", ""))
                duration = (last_time - first_time).total_seconds()
            except Exception as e:
                logger.debug(f"Could not parse timestamps: {e}")
                duration = 0
            
            # Format content
            content = self._format_task_content(task, app, steps, duration)
            
            # Create document
            doc = Document(
                page_content=content,
                metadata={
                    "task": task,
                    "app": app,
                    "status": "success",
                    "steps_count": len(steps),
                    "duration": duration,
                    "file": task_path.name,
                    "timestamp": started_at
                }
            )
            
            # Add to vectorstore
            self.vectorstore.add_documents([doc])
            
            print(f"✅ Task added to RAG! ({len(steps)} steps)")
            
        except Exception as e:
            print(f"❌ Error adding task: {e}")
            import traceback
            traceback.print_exc()
    
    def query(self, question: str, verbose=True) -> Dict:
        """
        Query the RAG system with a natural language question
        
        Args:
            question: Natural language question
            verbose: Print detailed info
        
        Returns:
            Dict with answer and source documents
        """
        if not self.retriever:
            raise ValueError("❌ Vector store not loaded! Call load_vectorstore() first.")
        
        if verbose:
            print(f"\n🔍 RAG Query: '{question}'")
        
        prompt_template = """You are an expert at web automation tasks. Use the following context from successful past tasks to answer the question.

Context from past successful tasks:
{context}

Question: {question}

Instructions:
- If the context contains relevant information, provide a specific, actionable answer
- Include specific element names, button labels, and step sequences
- If the context mentions failures or issues, explain what works instead
- If you're not sure, say so
- Keep answers concise and practical

Answer:"""

        PROMPT = PromptTemplate(
            template=prompt_template,
            input_variables=["context", "question"]
        )
        
        if not self.retriever:
            self._create_retriever()
        docs = self.retriever.get_relevant_documents(question)
        context = "\n\n".join(doc.page_content for doc in docs)
        prompt = PROMPT.format(context=context, question=question)
        
        response = self.llm.invoke(prompt)
        answer = getattr(response, "content", response)
        sources = docs
        
        if verbose:
            print(f"\n💡 Answer: {answer}\n")
            print(f"📚 Based on {len(sources)} relevant past tasks:")
            for i, doc in enumerate(sources, 1):
                task = doc.metadata.get("task", "Unknown")
                print(f"   {i}. {task}")
        
        return {
            "answer": answer,
            "sources": sources,
            "source_tasks": [doc.metadata.get("task") for doc in sources],
            "source_files": [doc.metadata.get("file") for doc in sources]
        }
    
    def get_workflow_hint(self, task_description: str, app: str) -> str:
        """
        Get workflow hints for a specific task
        
        Use this in your agent before starting a task!
        """
        question = f"How do I complete this task in {app}: '{task_description}'? Give me specific steps and element names."
        result = self.query(question, verbose=False)
        return result["answer"]
    
    def check_common_failures(self, action: str, target: str, app: str) -> str:
        """
        Check if an action commonly fails and what works instead
        
        Use this before taking an action that might fail!
        """
        question = f"In {app}, does the action '{action}' on element '{target}' commonly fail? If so, what should I try instead?"
        result = self.query(question, verbose=False)
        return result["answer"]
    
    def get_element_hint(self, element_description: str, context: str, app: str) -> str:
        """
        Get hints about finding a specific UI element
        
        Use this when looking for an element!
        """
        question = f"In {app} when {context}, how do I find or interact with '{element_description}'? What's the exact element name or selector?"
        result = self.query(question, verbose=False)
        return result["answer"]
    
    def get_stats(self):
        """Get RAG statistics"""
        if not self.vectorstore:
            print("❌ Vector store not loaded")
            return
        
        collection = self.vectorstore._collection
        count = collection.count()
        
        print(f"\n📊 RAG STATISTICS:")
        print(f"   📦 Total documents: {count}")
        print(f"   📍 Storage location: {self.persist_dir}")
        print(f"   🔑 Using API key: {self.api_key[:20]}...")
        
        return {"document_count": count}
    
    def test_embedding(self, text="Hello, world!"):
        """Test if embeddings are working"""
        print(f"\n🧪 Testing Gemini embeddings...")
        print(f"   Text: '{text}'")
        
        try:
            result = self.embeddings.embed_query(text)
            print(f"✅ Embedding successful!")
            print(f"   Vector dimensions: {len(result)}")
            print(f"   First 5 values: {result[:5]}")
            return True
        except Exception as e:
            print(f"❌ Embedding failed: {e}")
            return False


def setup_rag(dataset_dir="dataset", force_rebuild=False):
    """
    One-time setup: Build RAG from existing task logs
    
    Usage:
        from src.rag.gemini_rag import setup_rag
        rag = setup_rag()
    """
    print("="*60)
    print("🚀 SETTING UP GEMINI RAG")
    print("="*60)
    
    rag = GeminiRAG(dataset_dir=dataset_dir)
    
    if not rag.test_embedding():
        print("\n❌ Embeddings test failed! Check your API key.")
        return None
    
    rag.build_vectorstore(force_rebuild=force_rebuild)
    
    if rag.vectorstore:
        print("\n" + "="*60)
        print("✅ RAG SETUP COMPLETE!")
        print("="*60)
        rag.get_stats()
        return rag
    
    return None


def load_rag(dataset_dir="dataset"):
    """
    Normal usage: Load existing RAG
    
    Usage:
        from src.rag.gemini_rag import load_rag
        rag = load_rag()
    """
    rag = GeminiRAG(dataset_dir=dataset_dir)
    
    if rag.load_vectorstore():
        return rag
    
    print("\n💡 Tip: Run setup_rag() first to build the vector store!")
    return None


if __name__ == "__main__":
    print("\n" + "="*60)
    print("🧪 TESTING GEMINI RAG")
    print("="*60)
    
    rag = setup_rag(force_rebuild=False)
    
    if rag:
        print("\n" + "="*60)
        print("📝 RUNNING TEST QUERIES")
        print("="*60)
        
        test_queries = [
            "How do I create a project with a status in Linear?",
            "What's the correct way to open the status dropdown in Linear?",
            "Does clicking 'Change project' button work in Linear project modal?",
        ]
        
        for query in test_queries:
            print("\n" + "-"*60)
            result = rag.query(query)
            print("-"*60)
