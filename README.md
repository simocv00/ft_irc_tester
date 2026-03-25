## Automated Integration Tester

This repository includes a comprehensive, automated Python integration tester , that acts as a fully compliant IRC client. It operates as a black-box tester over raw TCP sockets, validating the server's stability and strict compliance with the core IRC RFC protocols.

### What it Tests
- **Authentication:** Validates connection sequences (`PASS` -> `NICK` -> `USER`), missing parameters (`461`), and command rejections prior to registration (`451`).
- **Data Validation:** Tests erroneous nicknames (e.g., symbols, numbers) and verifies that unique nickname collisions correctly return `ERR_NICKNAMEINUSE` (`433`).
- **Channel Routing:** Tests invalid channel names (missing `#`, restricted characters) and checks the stability of `JOIN` -> `PART` -> `JOIN` event loops.
- **Privileges & Modes (+itkol):**
  - **`+t` (Topic):** Ensures only Channel Operators can set topics.
  - **`+l` (Limit):** Verifies the server correctly drops join attempts (`471`) once the user capacity limit is reached.
  - **`+k` (Key):** Guards channels with passwords, ensuring users missing the key receive `475`.
  - **`+i` (Invite):** Restricts channels, validating that standard joins fail (`473`) and that the `INVITE` sequence functions correctly.
  - **`+o` (Operator):** Ensures standard users are blocked from executing operator-exclusive commands like `KICK` (`482`).
- **Messaging:** Handles structural routing checks for `PRIVMSG` targeted at both channels and specific peers, including `401` states for unknown targets.
- **Concurrency Load:** Dynamically spawns concurrent multi-threaded connections to test the reliability and threshold limits of the server's event loop via `poll()`.

### How to Run the Tester
You can run the script manually against a locally running server by passing the target port and the server password.

```bash
# General syntax
python3 irc_tester.py <port> <password>

# Example usage
python3 irc_tester.py 8080 my_password
