#include "warehouse_core.hpp"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include <unordered_map>

namespace {

volatile std::sig_atomic_t g_running = 1;
int g_server_fd = -1;

void handle_signal(int) {
  g_running = 0;
  if (g_server_fd >= 0) {
    ::close(g_server_fd);
    g_server_fd = -1;
  }
}

int parse_int_arg(char* value, int fallback) {
  if (value == nullptr) {
    return fallback;
  }
  return std::atoi(value);
}

std::unordered_map<std::string, std::string> parse_query(const std::string& query) {
  std::unordered_map<std::string, std::string> result;
  std::stringstream stream(query);
  std::string pair;
  while (std::getline(stream, pair, '&')) {
    const auto eq = pair.find('=');
    if (eq == std::string::npos) {
      result.emplace(pair, "");
    } else {
      result.emplace(pair.substr(0, eq), pair.substr(eq + 1));
    }
  }
  return result;
}

std::string http_response(std::string_view status, std::string_view content_type, const std::string& body) {
  std::ostringstream out;
  out << "HTTP/1.1 " << status << "\r\n"
      << "Content-Type: " << content_type << "\r\n"
      << "Access-Control-Allow-Origin: *\r\n"
      << "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
      << "Access-Control-Allow-Headers: Content-Type\r\n"
      << "Content-Length: " << body.size() << "\r\n"
      << "Connection: close\r\n\r\n"
      << body;
  return out.str();
}

}  // namespace

int main(int argc, char** argv) {
  int port = 8080;
  std::uint32_t seed = 1337;

  for (int index = 1; index < argc; ++index) {
    std::string_view arg = argv[index];
    if (arg == "--port") {
      port = parse_int_arg(index + 1 < argc ? argv[++index] : nullptr, port);
    } else if (arg == "--seed") {
      seed = static_cast<std::uint32_t>(parse_int_arg(index + 1 < argc ? argv[++index] : nullptr, static_cast<int>(seed)));
    }
  }

  aw::WarehouseCore core;
  core.reset(seed);

  const int server_fd = ::socket(AF_INET, SOCK_STREAM, 0);
  if (server_fd < 0) {
    std::perror("socket");
    return 1;
  }
  g_server_fd = server_fd;

  struct sigaction action {};
  action.sa_handler = handle_signal;
  sigemptyset(&action.sa_mask);
  action.sa_flags = 0;
  sigaction(SIGINT, &action, nullptr);
  sigaction(SIGTERM, &action, nullptr);

  int yes = 1;
  ::setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

  sockaddr_in address {};
  address.sin_family = AF_INET;
  address.sin_addr.s_addr = htonl(INADDR_ANY);
  address.sin_port = htons(static_cast<uint16_t>(port));

  if (::bind(server_fd, reinterpret_cast<sockaddr*>(&address), sizeof(address)) < 0) {
    std::perror("bind");
    ::close(server_fd);
    return 1;
  }

  if (::listen(server_fd, 16) < 0) {
    std::perror("listen");
    ::close(server_fd);
    return 1;
  }

  std::cout << "warehouse_server listening on http://127.0.0.1:" << port << std::endl;

  while (g_running) {
    sockaddr_in client_addr {};
    socklen_t client_len = sizeof(client_addr);
    const int client_fd = ::accept(server_fd, reinterpret_cast<sockaddr*>(&client_addr), &client_len);
    if (client_fd < 0) {
      if (!g_running || errno == EBADF) {
        break;
      }
      if (errno == EINTR) {
        continue;
      }
      std::perror("accept");
      break;
    }

    char buffer[8192];
    const ssize_t bytes = ::read(client_fd, buffer, sizeof(buffer) - 1);
    if (bytes <= 0) {
      ::close(client_fd);
      continue;
    }
    buffer[bytes] = '\0';

    std::string request(buffer);
    const auto request_line_end = request.find("\r\n");
    const auto request_line = request.substr(0, request_line_end);

    std::string method;
    std::string target;
    std::stringstream request_line_stream(request_line);
    request_line_stream >> method >> target;

    std::string path = target;
    std::unordered_map<std::string, std::string> query_params;
    const auto query_pos = target.find('?');
    if (query_pos != std::string::npos) {
      path = target.substr(0, query_pos);
      query_params = parse_query(target.substr(query_pos + 1));
    }

    std::string response;
    if (method == "OPTIONS") {
      response = http_response("204 No Content", "text/plain", "");
    } else if (path == "/health") {
      response = http_response("200 OK", "application/json", core.health_json());
    } else if (path == "/reset") {
      if (const auto it = query_params.find("seed"); it != query_params.end()) {
        seed = static_cast<std::uint32_t>(std::atoi(it->second.c_str()));
      }
      core.reset(seed);
      response = http_response("200 OK", "application/json", core.snapshot_json());
    } else if (path == "/pause") {
      core.pause();
      response = http_response("200 OK", "application/json", core.snapshot_json());
    } else if (path == "/resume") {
      core.resume();
      response = http_response("200 OK", "application/json", core.snapshot_json());
    } else if (path == "/speed") {
      if (const auto it = query_params.find("value"); it != query_params.end()) {
        core.set_speed(std::atof(it->second.c_str()));
      }
      response = http_response("200 OK", "application/json", core.snapshot_json());
    } else if (path == "/snapshot") {
      int ticks = 0;
      if (const auto it = query_params.find("step"); it != query_params.end()) {
        ticks = std::max(0, std::atoi(it->second.c_str()));
      }
      if (ticks > 0) {
        core.step(ticks);
      }
      response = http_response("200 OK", "application/json", core.snapshot_json());
    } else if (path == "/step") {
      int ticks = 1;
      if (const auto it = query_params.find("ticks"); it != query_params.end()) {
        ticks = std::max(0, std::atoi(it->second.c_str()));
      }
      core.step(ticks);
      response = http_response("200 OK", "application/json", core.snapshot_json());
    } else {
      response = http_response("404 Not Found", "application/json", R"({"error":"not found"})");
    }

    ::write(client_fd, response.data(), response.size());
    ::close(client_fd);
  }

  ::close(server_fd);
  g_server_fd = -1;
  return 0;
}
