"""Terminal client. Use streamlit run streamlit_app.py for the web interface."""
import argparse
from codeforge.config import Settings, TutorError
from codeforge.storage.vectors import get_vector_store
from codeforge.storage.conversations import ConversationStore
from codeforge.workflow import Tutor

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", default="default")
    args = parser.parse_args()
    try:
        settings = Settings.from_env()
        tutor = Tutor(get_vector_store(settings,args.session), ConversationStore(settings.root / "conversations.sqlite3"), settings)
        print(f"CodeForge-AI | {settings.mode} | session: {args.session} | type exit to quit")
        while True:
            question = input("You: ")
            if question.lower().strip() == "exit":
                break
            try:
                result = tutor.ask(question,args.session)
                print(result["answer"])
                for source in result["sources"]:
                    print(f"[{source['id']}] {source['source']}, {source.get('location', 'Page ' + str(source['page']))}")
            except TutorError as exc:
                print(exc)
    except (EOFError, KeyboardInterrupt):
        print("\nGoodbye.")
    except TutorError as exc:
        parser.exit(1,f"{exc}\n")

if __name__ == "__main__":
    main()
