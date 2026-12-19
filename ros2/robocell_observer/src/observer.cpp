#include <chrono>
#include <functional>
#include <memory>

#include <diagnostic_msgs/msg/diagnostic_array.hpp>
#include <message_filters/subscriber.h>
#include <message_filters/time_synchronizer.h>
#include <rclcpp/rclcpp.hpp>

#include "check.hpp"

using namespace std::chrono_literals;
using Joints = sensor_msgs::msg::JointState;
using Tool = geometry_msgs::msg::PoseStamped;
using Diagnostics = diagnostic_msgs::msg::DiagnosticArray;
using Status = diagnostic_msgs::msg::DiagnosticStatus;
using SteadyClock = std::chrono::steady_clock;

class Observer : public rclcpp::Node {
 public:
  Observer()
      : Node("observer", "/robocell_x"),
        joints_(this, "joint_states"),
        tool_(this, "tool_pose"),
        sync_(joints_, tool_, 16) {
    output_ = create_publisher<Diagnostics>("kinematics", 10);
    sync_.registerCallback(std::bind(&Observer::validate, this, std::placeholders::_1,
                                     std::placeholders::_2));
    timer_ = create_wall_timer(500ms, [this] {
      if (SteadyClock::now() - received_ > 500ms) {
        publish(Status::STALE, "No synchronized telemetry");
      }
    });
  }

 private:
  void validate(const Joints::ConstSharedPtr &joints, const Tool::ConstSharedPtr &tool) {
    received_ = SteadyClock::now();
    const auto result = robocell::check(*joints, *tool);
    publish(result.valid ? Status::OK : Status::ERROR, result.description);
  }

  void publish(uint8_t level, const std::string &message) {
    Diagnostics diagnostics;
    diagnostics.header.stamp = now();
    Status status;
    status.level = level;
    status.name = "robocell_x/kinematics";
    status.hardware_id = "simulation";
    status.message = message;
    diagnostics.status.push_back(status);
    output_->publish(diagnostics);
  }

  message_filters::Subscriber<Joints> joints_;
  message_filters::Subscriber<Tool> tool_;
  message_filters::TimeSynchronizer<Joints, Tool> sync_;
  rclcpp::Publisher<Diagnostics>::SharedPtr output_;
  rclcpp::TimerBase::SharedPtr timer_;
  SteadyClock::time_point received_{SteadyClock::now()};
};

int main(int argc, char **argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<Observer>());
  rclcpp::shutdown();
  return 0;
}
