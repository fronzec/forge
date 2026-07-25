# ⚒️ forge

A space for experimenting with emerging standards, architectures, and engineering concepts.

Here, ideas are tested through working software: assumptions are challenged, tradeoffs are made explicit, and learning matters more than convention.

## Experiments

Use the [concept guidelines](docs/concepts.md) to place experiments by engineering question. New experiments should also follow the [experiment README guideline](docs/experiment-readme-guideline.md) so their intent, execution, and verification remain useful to both humans and agents.

| Experiment | Purpose |
| --- | --- |
| [Application boundaries / Express Generator](application-boundaries/express-generator/node-express/) | Record the conventional routers, views, middleware, and error boundaries generated for Express. |
| [Application boundaries / Express Hello World](application-boundaries/hello-world/node-express/) | Demonstrate the minimum Express route and server lifecycle. |
| [Application boundaries / Markdown notes with SQLite](application-boundaries/markdown-notes/go-sqlite/) | Persist notes behind a repository boundary with a framework-free client. |
| [Application boundaries / TODO service with Express and Sequelize](application-boundaries/todo-service/node-express-sequelize/) | Separate routing, controllers, and PostgreSQL persistence in a small task service. |
| [Batch processing / generic jobs with GoBatch](batch-processing/generic-jobs/go-gobatch/) | Preserve a parked reader-processor-writer and partitioning proof of concept. |
| [Batch processing / Spring Batch log aggregation](batch-processing/log-aggregation/java-spring-batch/) | Import CSV log records through a chunk-oriented batch job. |
| [Desktop UI architecture / Qt Quick + PySide6](desktop-ui-architecture/qt-quick/python-pyside6/) | Compare a QML view with a minimal Python bootstrap. |
| [Desktop UI architecture / Qt Widgets + PySide6](desktop-ui-architecture/qt-widgets/python-pyside6/) | Demonstrate widget composition and signal-slot interaction. |
| [Desktop UI architecture / Terminal UI with Textual](desktop-ui-architecture/terminal-ui/python-textual/) | Explore a responsive stateful terminal UI with separated services, adapters, and rendering. |
| [External service integration / cached weather + `net/http`](external-service-integration/cached-weather/go-net-http/) | Wrap a weather API with Redis caching and per-IP rate limiting. |
| [External service integration / TMDB + Cobra](external-service-integration/tmdb/go-cobra/) | Explore a typed API client behind a Cobra command interface. |
| [HTTP semantics and contracts / DNF history with FastAPI](http-semantics-and-contracts/system-history/python-fastapi/) | Parse local DNF transaction history through an asynchronous HTTP endpoint. |
| [HTTP semantics and contracts / HTTP QUERY / Node.js + Fastify](http-semantics-and-contracts/http-query/node-fastify/) | Explore body-bearing HTTP QUERY requests with Fastify. |
| [HTTP semantics and contracts / Request validation with FastAPI](http-semantics-and-contracts/request-validation/python-fastapi/) | Demonstrate typed path, query, and body validation with FastAPI and Pydantic. |
| [HTTP semantics and contracts / Routing CRUD with Chi](http-semantics-and-contracts/routing-crud/go-chi/) | Explore resource-oriented routing while proxying CRUD requests. |
| [Numeric precision / money with decimal libraries](numeric-precision/money/go-decimal/) | Compare floating-point pitfalls with rational and decimal representations. |
| [Storage architecture / database sharding / order service with Spring and ShardingSphere](storage-architecture/order-service/java-spring-shardingsphere/) | Route orders across two MySQL databases by order ID parity. |
| [Storage architecture / in-memory key-value store](storage-architecture/key-value-store/go-http/) | Expose a concurrent map through HTTP with Prometheus instrumentation. |
