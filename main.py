from agent.agent import DatabaseAgent


def banner():

    print("=" * 60)

    print("AI DATABASE ADMINISTRATOR")

    print("=" * 60)


def main():

    banner()

    agent = DatabaseAgent()

    while True:

        command = input("\nDBA> ")

        if command.lower() in ["exit", "quit"]:

            print("Goodbye.")

            break

        try:

            response = agent.run(command)

            print()

            print(response)

        except KeyboardInterrupt:

            print("\nInterrupted.")

        except Exception as e:

            print(f"\nError: {e}")


if __name__ == "__main__":

    main()