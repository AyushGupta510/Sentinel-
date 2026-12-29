# 

You can use coding agents extensively, but I would divide the work into tasks where AI is strong and tasks where you need to understand and verify the core logic.

|Work|How AI should help|
|---|---|
|FastAPI boilerplate|Generate routes, schemas and basic tests|
|SDK development|Generate wrappers and instrumentation examples|
|Provider integrations|Generate API clients and adapter tests from official documentation|
|Dashboard|Generate components and chart layouts|
|Database|Draft migrations and SQL queries|
|LangGraph|Help design nodes, state and routing|
|Model evaluation|Generate test cases and evaluation reports|
|Security|Review permissions, data flow and threat scenarios|
|Documentation|Maintain setup instructions and API references|

### **The best AI-assisted development process**

For every feature, use this sequence:

1. Give the coding agent the relevant architecture and requirements.
    
2. Ask it to explain its proposed implementation before editing.
    
3. Ask it to implement one small module at a time.
    
4. Require tests and error handling.
    
5. Run the application and examine actual behavior.
    
6. Ask for a separate review of security, tenant isolation and missing tests.
    
7. Understand the implementation before committing it.
    

For instance, don't prompt an AI coding tool with:

> Build the complete Sentinel platform.

That's too broad. It will generate a large amount of interconnected code that is difficult to understand and debug.

Instead:

> Implement the telemetry ingestion endpoint described in our architecture. First explain the request lifecycle, authentication, validation and database writes. Then implement the endpoint with Pydantic schemas, tenant authorization, tests and error handling. Do not modify unrelated modules.

Use AI for repetitive implementation, boilerplate, test generation and code review. Keep ownership of the product's data contracts, model recommendation logic, security policies and core business decisions.

Never put production credentials, private customer logs or real users' sensitive conversations into an AI coding tool without an appropriate data-handling arrangement.

