import os
from dotenv import load_dotenv

load_dotenv()
if os.getenv("GROQ_API_KEY"):
    print("Groq key loaded.")
else:
    print("Groq key is missing.")

from graph import graph
from langgraph.types import Command
import uuid


print("\n===== VOLTCARE AI =====")
print("Automotive and EV Service Management\n")

while True:

    message = input("\nCustomer enquiry (type exit to stop): ")

    if message.lower() == "exit":
        print("VoltCare AI stopped.")
        break

    # Create a unique ID for this request
    config = {
        "configurable": {
            "thread_id": str(uuid.uuid4())
        }
    }

    try:

        # Start the workflow
        result = graph.invoke(
            {"message": message},
            config=config
        )

        # Check whether owner approval is required
        if "__interrupt__" in result:

            approval_data = result["__interrupt__"][0].value

            print("\n===== OWNER APPROVAL REQUIRED =====")
            print("Customer:", approval_data["request"]["customer_name"])
            print("Vehicle:", approval_data["request"]["vehicle_model"])
            print("Service:", approval_data["request"]["service_type"])
            print("Estimated Cost:", approval_data["request"]["estimated_cost"])
            print("Preferred Date:", approval_data["request"]["preferred_date"])

            answer = input("\nApprove this request? (yes/no): ")

            # Resume the workflow
            result = graph.invoke(
                Command(resume=answer),
                config=config
            )

        print("\n===== VOLTCARE AI RESPONSE =====")
        print(result.get("reply", "Workflow completed."))

    except Exception as e:
        print("\nError:", e)