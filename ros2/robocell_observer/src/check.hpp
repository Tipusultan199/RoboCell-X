#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <string>

#include <geometry_msgs/msg/pose_stamped.hpp>
#include <sensor_msgs/msg/joint_state.hpp>

namespace robocell {

struct Result {
  bool valid;
  std::string description;
};

inline Result check(const sensor_msgs::msg::JointState &joints,
                    const geometry_msgs::msg::PoseStamped &tool) {
  constexpr std::array names{"shoulder", "elbow", "slide", "wrist"};
  constexpr std::array lower{-3.4, 0.15, 0.022, -2.4};
  constexpr std::array upper{0.25, 2.8, 0.255, 2.4};
  if (joints.name.size() != names.size() || joints.position.size() != names.size() ||
      tool.header.frame_id != "cell_world") {
    return {false, "Invalid telemetry schema"};
  }
  std::array<double, 4> angles{};
  for (size_t index = 0; index < names.size(); ++index) {
    const auto found = std::find(joints.name.begin(), joints.name.end(), names[index]);
    if (found == joints.name.end()) {
      return {false, "Missing joint"};
    }
    const auto value = joints.position[found - joints.name.begin()];
    if (!std::isfinite(value) || value < lower[index] || value > upper[index]) {
      return {false, "Joint outside envelope"};
    }
    angles[index] = value;
  }
  const auto [shoulder, elbow, slide, wrist] = angles;
  const double forward = 0.40 * std::cos(shoulder) + 0.36 * std::cos(shoulder + elbow);
  const double lateral = 0.16 + 0.40 * std::sin(shoulder) + 0.36 * std::sin(shoulder + elbow);
  const auto &point = tool.pose.position;
  const auto error = std::hypot(point.x - forward, point.y - lateral, point.z - slide);
  if (!std::isfinite(error) || error > 0.001) {
    return {false, "TCP residual above 1 mm"};
  }
  const double half_yaw = (shoulder + elbow + wrist) * 0.5;
  const auto &rotation = tool.pose.orientation;
  const double norm = std::hypot(std::hypot(rotation.x, rotation.y),
                                 std::hypot(rotation.z, rotation.w));
  const double dot = rotation.z * std::sin(half_yaw) + rotation.w * std::cos(half_yaw);
  if (!std::isfinite(norm) || std::abs(norm - 1.0) > 1e-6 ||
      std::abs(dot / norm) < std::cos(0.005)) {
    return {false, "TCP orientation mismatch"};
  }
  return {true, "Kinematics consistent"};
}

}
