# Security policy

## Reporting a problem

If you find a security problem in this project, please open an issue on this repository and describe it
without posting working exploit details or any secrets. I will read it and reply when I can. This is a
personal project, so there is no guaranteed response time.

## Scope

I only support the latest commit on `main`. The project runs fixed SQL files against a throwaway in-memory
database filled with fake data. It reads no user data and opens no network connections.

The relevant risks are handled and tested: the query name given on the command line is validated against a
whitelist (no path traversal), and no user input is ever placed inside SQL.
