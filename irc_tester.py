#!/usr/bin/env python3

import socket
import time
import threading
import sys

class IRCClient:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(2.0)
        self.buffer = ""
        self.connected = False

    def connect(self):
        try:
            self.sock.connect((self.host, self.port))
            self.connected = True
            return True, ""
        except ConnectionRefusedError:
            return False, f"Failed to connect to {self.host}:{self.port} - Connection refused"

    def send(self, msg):
        if not self.connected:
            return
        self.sock.send((msg + "\r\n").encode())
        time.sleep(0.1)

    def recv_lines(self):
        if not self.connected:
            return []
        try:
            data = self.sock.recv(4096).decode('utf-8', errors='ignore')
            if not data:
                self.connected = False
                return []
            self.buffer += data
            lines = self.buffer.split('\r\n')
            self.buffer = lines.pop()
            return lines
        except socket.timeout:
            return []
        except Exception:
            return []

    def expect(self, code, timeout_retries=5):
        received = []
        for _ in range(timeout_retries):
            lines = self.recv_lines()
            for line in lines:
                received.append(line)
                parts = line.split()
                if len(parts) > 1 and parts[1] == str(code):
                    return True, ""
                elif len(parts) > 0 and parts[0] == str(code):
                    return True, ""
            time.sleep(0.1)
        if not received:
            return False, f"Expected {code}, but got nothing/timeout."
        else:
            return False, f"Expected {code}, but got: {received}"

    def close(self):
        self.sock.close()
        self.connected = False

def print_test_result(name, passed, details=""):
    color = "\033[92m" if passed else "\033[91m"
    reset = "\033[0m"
    status = "PASS" if passed else "FAIL"
    if passed:
        print(f"[{color}{status}{reset}] {name}")
    else:
        print(f"[{color}{status}{reset}] {name} \n      -> {details}")

def auth(client, password, nick, user):
    client.send(f"PASS {password}")
    client.send(f"NICK {nick}")
    client.send(f"USER {user} 0 * :{user}")
    return client.expect("001")


# ------------------------------------------------------------------------------
# SYNTAX & AUTH TESTS
# ------------------------------------------------------------------------------
def test_must_register_first(port, password):
    client = IRCClient('127.0.0.1', port)
    ok, err = client.connect()
    if not ok: return print_test_result("Command before auth", False, err)
    
    client.send("JOIN #test")
    passed, reason = client.expect(451)
    print_test_result("Command before auth (JOIN rejected)", passed, reason)
    client.close()

def test_syntax_parameters(port, password):
    client = IRCClient('127.0.0.1', port)
    ok, err = client.connect()
    if not ok: return print_test_result("Syntax Check", False, err)
    
    client.send("PASS")
    p1, r1 = client.expect(461)
    if not p1:
        print_test_result("Missing Params PASS", False, r1)
        return client.close()
    
    client.send(f"PASS {password}")
    client.send("NICK")
    p2, r2 = client.expect(431)
    if not p2:
        print_test_result("Missing Params NICK", False, r2)
        return client.close()

    client.send("USER")
    p3, r3 = client.expect(461)
    
    print_test_result("Missing Params Syntax Check", p3, r3)
    client.close()

def test_nickname_rules(port, password):
    client = IRCClient('127.0.0.1', port)
    ok, err = client.connect()
    if not ok: return print_test_result("Nickname Validation", False, err)
    client.send(f"PASS {password}")
    
    client.send("NICK 1badnick")
    p1, r1 = client.expect(432)
    if not p1: return print_test_result("Nickname rules (start digit)", False, r1)
    
    client.send("NICK bad@nick!")
    p2, r2 = client.expect(432)
    if not p2: return print_test_result("Nickname rules (bad characters)", False, r2)

    client.send("NICK GoodNick_123")
    client.send("USER usr 0 * :Real Name")
    p3, r3 = client.expect("001")
    
    print_test_result("Nickname Validation Rules", p3, r3)
    client.close()

def test_unique_nickname(port, password):
    c1 = IRCClient('127.0.0.1', port)
    c1.connect()
    p1, r1 = auth(c1, password, "UniqueBob", "bob")
    if not p1: return print_test_result("Unique Nickname Setup", False, r1)

    c2 = IRCClient('127.0.0.1', port)
    c2.connect()
    c2.send(f"PASS {password}")
    c2.send("NICK UniqueBob")
    
    passed, reason = c2.expect(433)
    print_test_result("Unique Nickname (Collision)", passed, reason)

    c1.close()
    c2.close()

def test_channel_rules_and_flow(port, password):
    client = IRCClient('127.0.0.1', port)
    client.connect()
    p1, r1 = auth(client, password, "ChanTester", "chan")
    if not p1: return print_test_result("Channel rules setup", False, r1)
    
    client.send("JOIN badchannel")
    p2, r2 = client.expect(403)
    if not p2: return print_test_result("Join without #", False, r2)

    client.send("JOIN #bad,chan")
    p3, r3 = client.expect(403)
    if not p3: return print_test_result("Join with comma", False, r3)

    client.send("JOIN #goodchan")
    client.send("PART #goodchan")
    client.send("JOIN #goodchan")
    
    lines = "\n".join(client.recv_lines() + client.recv_lines())
    passed = "JOIN :#goodchan" in lines and "PART :#goodchan" in lines or "PART #goodchan" in lines
    
    print_test_result("Channel Rules & Join/Part/Rejoin flow", passed, f"Expected JOIN and PART lines, got: {lines}")
    client.close()

# ------------------------------------------------------------------------------
# MODES, OPERATORS & ADVANCED COMMANDS
# ------------------------------------------------------------------------------

def test_operator_and_kick(port, password):
    op = IRCClient('127.0.0.1', port)
    victim = IRCClient('127.0.0.1', port)
    op.connect(); victim.connect()
    
    auth(op, password, "OpUser", "op")
    auth(victim, password, "VictimUser", "vic")
    
    op.send("JOIN #testop")
    time.sleep(0.1)
    victim.send("JOIN #testop")
    time.sleep(0.1)
    
    victim.send("KICK #testop OpUser :bye")
    p1, r1 = victim.expect(482)
    if not p1: return print_test_result("Operator Permissions & KICK", False, f"Expected 482 on victim KICK, got: {r1}")

    op.send("KICK #testop VictimUser :gtfo")
    passed2 = False
    lines = "\n".join(victim.recv_lines() + op.recv_lines())
    if "KICK #testop VictimUser" in lines:
        passed2 = True
    
    print_test_result("Operator Permissions & KICK", passed2, f"Expected KICK broadcast, got: {lines}")
    op.close(); victim.close()

def test_privmsg(port, password):
    c1 = IRCClient('127.0.0.1', port)
    c2 = IRCClient('127.0.0.1', port)
    c1.connect(); c2.connect()
    auth(c1, password, "Sender", "sender")
    auth(c2, password, "Receiver", "receiver")
    
    c1.send("PRIVMSG Receiver :Hello there!")
    passed1 = False
    for line in c2.recv_lines():
        if "PRIVMSG Receiver :Hello there!" in line:
            passed1 = True
    if not passed1: return print_test_result("PRIVMSG (User)", False, "Target user did not receive private message")
            
    c1.send("PRIVMSG Nobody :Hello?")
    p2, r2 = c1.expect(401)
    if not p2: return print_test_result("PRIVMSG (Non-existent)", False, f"Expected 401, got: {r2}")
    
    c1.send("JOIN #chatbox")
    c2.send("JOIN #chatbox")
    time.sleep(0.1)
    c2.recv_lines()
    c1.send("PRIVMSG #chatbox :Channel broadcast")
    passed3 = False
    for line in c2.recv_lines():
        if "PRIVMSG #chatbox :Channel broadcast" in line:
            passed3 = True
            
    print_test_result("PRIVMSG (User & Channel Routing)", passed3, "Target channel did not receive broadcast")
    c1.close(); c2.close()

def test_topic_mode_t(port, password):
    op = IRCClient('127.0.0.1', port)
    user = IRCClient('127.0.0.1', port)
    op.connect(); user.connect()
    
    auth(op, password, "TopicOp", "op")
    auth(user, password, "TopicUser", "user")
    
    op.send("JOIN #topicchan")
    user.send("JOIN #topicchan")
    time.sleep(0.1)
    
    op.send("TOPIC #topicchan :My Cool Topic")
    time.sleep(0.1)
    
    op.send("MODE #topicchan +t")
    time.sleep(0.1)
    
    user.send("TOPIC #topicchan :Bad Topic")
    passed, reason = user.expect(482)
    
    print_test_result("TOPIC command & MODE +t restrictions", passed, reason)
    op.close(); user.close()

def test_mode_l(port, password):
    c1 = IRCClient('127.0.0.1', port)
    c2 = IRCClient('127.0.0.1', port)
    c3 = IRCClient('127.0.0.1', port)
    c1.connect(); c2.connect(); c3.connect()
    auth(c1, password, "Limiter1", "l1")
    auth(c2, password, "Limiter2", "l2")
    auth(c3, password, "Limiter3", "l3")
    
    c1.send("JOIN #limited")
    c1.send("MODE #limited +l 2")
    time.sleep(0.1)
    
    c2.send("JOIN #limited")
    time.sleep(0.1)
    
    c3.send("JOIN #limited")
    passed, reason = c3.expect(471)
    
    print_test_result("MODE +l (Channel User Limits)", passed, reason)
    c1.close(); c2.close(); c3.close()

def test_mode_k(port, password):
    c1 = IRCClient('127.0.0.1', port)
    c2 = IRCClient('127.0.0.1', port)
    c1.connect(); c2.connect()
    auth(c1, password, "KeyUser1", "k1")
    auth(c2, password, "KeyUser2", "k2")
    
    c1.send("JOIN #keychan")
    c1.send("MODE #keychan +k secret")
    time.sleep(0.1)
    
    c2.send("JOIN #keychan")
    p1, r1 = c2.expect(475)
    if not p1: return print_test_result("MODE +k Validation", False, r1)
    
    c2.send("JOIN #keychan secret")
    op_lines = "\n".join(c1.recv_lines() + c2.recv_lines())
    passed = "JOIN :#keychan" in op_lines
    
    print_test_result("MODE +k (Channel Passwords)", passed, f"Expected JOIN success, but got: {op_lines}")
    c1.close(); c2.close()

def test_mode_i_and_invite(port, password):
    c1 = IRCClient('127.0.0.1', port)
    c2 = IRCClient('127.0.0.1', port)
    c1.connect(); c2.connect()
    auth(c1, password, "InvOp", "i1")
    auth(c2, password, "InvUser", "i2")
    
    c1.send("JOIN #invchan")
    c1.send("MODE #invchan +i")
    time.sleep(0.1)
    
    c2.send("JOIN #invchan")
    p1, r1 = c2.expect(473)
    if not p1: return print_test_result("MODE +i Block", False, r1)
    
    c1.send("INVITE InvUser #invchan")
    time.sleep(0.1)
    
    c2.send("JOIN #invchan")
    lines = "\n".join(c2.recv_lines())
    passed = "JOIN :#invchan" in lines
    
    print_test_result("MODE +i & INVITE command handling", passed, f"Expected JOIN success after INVITE, got: {lines}")
    c1.close(); c2.close()

def test_unknown_command(port, password):
    c = IRCClient('127.0.0.1', port)
    c.connect()
    auth(c, password, "UnkUser", "unk")
    
    c.send("XYZCOMMAND argument")
    passed, reason = c.expect(421) 
    
    print_test_result("ERR_UNKNOWNCOMMAND Handling", passed, reason)
    c.close()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 irc_tester.py <port> <password>")
        sys.exit(1)
        
    port = int(sys.argv[1])
    password = sys.argv[2]
    
    print(f"Running tests on port {port} with password '{password}'...")

    print("\n=== SYNTAX & AUTHENTICATION TESTS ===")
    test_must_register_first(port, password)
    test_syntax_parameters(port, password)
    
    print("\n=== NICKNAME TESTS ===")
    test_nickname_rules(port, password)
    test_unique_nickname(port, password)
    
    print("\n=== CHANNEL TESTS ===")
    test_channel_rules_and_flow(port, password)

    print("\n=== MODES, PRIVILEGES, & COMMANDS ===")
    test_operator_and_kick(port, password)
    test_privmsg(port, password)
    test_topic_mode_t(port, password)
    test_mode_l(port, password)
    test_mode_k(port, password)
    test_mode_i_and_invite(port, password)
    test_unknown_command(port, password)

    print("\nAll tests finished.")
