#include <limits>

#include <gtest/gtest.h>

#include "check.hpp"

class Kinematics : public testing::Test {
 protected:
  void SetUp() override {
    joints.name = {"slide", "wrist", "shoulder", "elbow"};
    joints.position = {0.16, 0.0, -std::acos(0.0), std::acos(0.0)};
    tool.header.frame_id = "cell_world";
    tool.pose.position.x = 0.36;
    tool.pose.position.y = -0.24;
    tool.pose.position.z = 0.16;
    tool.pose.orientation.w = 1.0;
  }
  sensor_msgs::msg::JointState joints;
  geometry_msgs::msg::PoseStamped tool;
};

TEST_F(Kinematics, AcceptsReorderedJointsAndEquivalentQuaternion) {
  EXPECT_TRUE(robocell::check(joints, tool).valid);
  tool.pose.orientation.w = -1.0;
  EXPECT_TRUE(robocell::check(joints, tool).valid);
}

TEST_F(Kinematics, RejectsIncorrectPose) {
  tool.pose.position.x += 0.002;
  EXPECT_FALSE(robocell::check(joints, tool).valid);
  tool.pose.position.x -= 0.002;
  joints.position[1] = 0.02;
  EXPECT_FALSE(robocell::check(joints, tool).valid);
}

TEST_F(Kinematics, RejectsMalformedAndNonFiniteInput) {
  joints.position[0] = std::numeric_limits<double>::quiet_NaN();
  EXPECT_FALSE(robocell::check(joints, tool).valid);
  joints.position[0] = 0.3;
  EXPECT_FALSE(robocell::check(joints, tool).valid);
  joints.position[0] = 0.16;
  joints.name[0] = "wrist";
  EXPECT_FALSE(robocell::check(joints, tool).valid);
  joints.position.clear();
  EXPECT_FALSE(robocell::check(joints, tool).valid);
}
