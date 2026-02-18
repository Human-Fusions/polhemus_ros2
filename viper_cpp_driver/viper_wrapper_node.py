#!/usr/bin/env python3
"""
ROS2 Node wrapping Polhemus Viper C++ SDK
Runs the C++ viper_test executable and publishes sensor data to ROS2 topics
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import Header
import subprocess
import threading
import re
import os
from scipy.spatial.transform import Rotation


class ViperCPPNode(Node):
    """ROS2 wrapper for Polhemus Viper C++ SDK"""
    
    def __init__(self):
        super().__init__('viper_cpp_node')
        
	# Declare parameters
        self.declare_parameter('cpp_sdk_path', '')
        self.declare_parameter('num_sensors', 5)
        self.declare_parameter('frame_id', 'viper_base')
        self.declare_parameter('topic_prefix', '/viper/hand')
        
        # Get parameters
        cpp_sdk_path = self.get_parameter('cpp_sdk_path').value
        self.num_sensors = self.get_parameter('num_sensors').value
        self.frame_id = self.get_parameter('frame_id').value
        self.topic_prefix = self.get_parameter('topic_prefix').value
        
        # Get sensor names from undeclared parameters (loaded from YAML)
        self.sensor_names = {}
        
        # Try to get sensor_names from parameters
        if self.has_parameter('sensor_names'):
            try:
                sensor_names_param = self.get_parameter('sensor_names').value
                if isinstance(sensor_names_param, dict):
                    for key, value in sensor_names_param.items():
                        sensor_id = int(key) if isinstance(key, str) else key
                        self.sensor_names[sensor_id] = str(value)
            except Exception as e:
                self.get_logger().warn(f'Could not load sensor_names from config: {e}')
        
        # Fill in default names for any missing sensors
        for sensor_id in range(1, self.num_sensors + 1):
            if sensor_id not in self.sensor_names:
                self.sensor_names[sensor_id] = f'sensor{sensor_id}'
        
        # Find viper_test executable
        if cpp_sdk_path:
            self.viper_executable = os.path.join(cpp_sdk_path, 'viper_test')
        else:
            # Default: look in package's cpp_sdk directory
            from ament_index_python.packages import get_package_share_directory
            pkg_dir = get_package_share_directory('viper_cpp_driver')
            self.viper_executable = os.path.join(pkg_dir, 'cpp_sdk', 'viper_test')
        
        self.get_logger().info(f'Using executable: {self.viper_executable}')
        
        # Check if executable exists
        if not os.path.exists(self.viper_executable):
            self.get_logger().error(f'Executable not found: {self.viper_executable}')
            raise FileNotFoundError(f'viper_test not found at {self.viper_executable}')
        
        # QoS profile for high-frequency sensor data
        sensor_qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=10
        )
        
        # Create publishers for each sensor
        self.pose_publishers = {}
        for sensor_id in range(1, self.num_sensors + 1):
            sensor_name = self.sensor_names[sensor_id]
            topic_name = f'{self.topic_prefix}/{sensor_name}/pose'
            
            self.pose_publishers[sensor_id] = self.create_publisher(
                PoseStamped,
                topic_name,
                sensor_qos
            )
            self.get_logger().info(f'Created publisher: {topic_name}')
        
        # State
        self.process = None
        self.running = False
        self.read_thread = None
        
        # Statistics
        self.frame_count = 0
        self.error_count = 0
        
        self.get_logger().info('Viper C++ Node initialized')
    
    def start(self):
        """Start the C++ viper_test process and begin streaming"""
        try:
            # Get the directory of the executable
            exec_dir = os.path.dirname(self.viper_executable)
            
            # Start process
            self.process = subprocess.Popen(
                [self.viper_executable],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=1,
                universal_newlines=True,
                cwd=exec_dir  # Run in executable's directory
            )
            
            self.get_logger().info('✓ Started viper_test process')
            
            # Give it a moment to initialize
            import time
            time.sleep(0.5)
            
            # Send 'C' command to start continuous streaming
            self.process.stdin.write('C\n')
            self.process.stdin.flush()
            self.get_logger().info('✓ Sent continuous mode command')
            
            # Start reading thread
            self.running = True
            self.read_thread = threading.Thread(target=self._read_output, daemon=True)
            self.read_thread.start()
            
            return True
            
        except Exception as e:
            self.get_logger().error(f'Failed to start: {e}')
            import traceback
            self.get_logger().error(traceback.format_exc())
            return False
    
    def stop(self):
        """Stop streaming and terminate process"""
        self.running = False
        
        if self.process:
            try:
                # Send 'P' to stop continuous mode
                self.process.stdin.write('P\n')
                self.process.stdin.flush()
                
                # Send Ctrl+X to exit (ASCII 24)
                self.process.stdin.write(chr(24) + '\n')
                self.process.stdin.flush()
                
                # Wait a bit then terminate
                import time
                time.sleep(0.5)
                self.process.terminate()
                self.process.wait(timeout=2)
                
            except Exception as e:
                self.get_logger().warn(f'Error stopping process gracefully: {e}')
                try:
                    self.process.kill()
                except:
                    pass
            
            self.get_logger().info('Stopped viper_test process')
    
    def _read_output(self):
        """Read and parse output from viper_test"""
        # Regex to match sensor data lines:
        # Format: sensor_id x y z ori1 ori2 ori3
        pattern = re.compile(
            r'^(\d+)\s+'  # Sensor ID
            r'([-\d.]+)\s+'  # X position
            r'([-\d.]+)\s+'  # Y position  
            r'([-\d.]+)\s+'  # Z position
            r'([-\d.]+)\s+'  # Orientation 1
            r'([-\d.]+)\s+'  # Orientation 2
            r'([-\d.]+)'     # Orientation 3
        )
        
        self.get_logger().info('Started reading sensor data...')
        
        while self.running and self.process:
            try:
                line = self.process.stdout.readline()
                
                if not line:
                    # End of stream
                    break
                
                line = line.strip()
                
                # Try to parse as sensor data
                match = pattern.match(line)
                if match:
                    sensor_id = int(match.group(1))
                    x = float(match.group(2))
                    y = float(match.group(3))
                    z = float(match.group(4))
                    ori1 = float(match.group(5))
                    ori2 = float(match.group(6))
                    ori3 = float(match.group(7))
                    
                    # Publish
                    self._publish_sensor_data(sensor_id, x, y, z, ori1, ori2, ori3)
                    self.frame_count += 1
                    
                    # Log stats every 1000 frames
                    if self.frame_count % 1000 == 0:
                        self.get_logger().info(
                            f'Frames published: {self.frame_count}'
                        )
                
            except Exception as e:
                self.error_count += 1
                if self.error_count % 100 == 0:
                    self.get_logger().warn(
                        f'Parse errors: {self.error_count} - {e}'
                    )
    
    def _publish_sensor_data(self, sensor_id, x, y, z, ori1, ori2, ori3):
        """Convert and publish sensor data to ROS topic"""
        if sensor_id not in self.pose_publishers:
            return
        
        # Create message
        pose_msg = PoseStamped()
        pose_msg.header = Header()
        pose_msg.header.stamp = self.get_clock().now().to_msg()
        pose_msg.header.frame_id = self.frame_id
        
        # Position (appears to be in meters)
        pose_msg.pose.position.x = float(x)
        pose_msg.pose.position.y = float(y)
        pose_msg.pose.position.z = float(z)
        
        # Orientation - convert Euler angles to quaternion
        # Assuming ori1, ori2, ori3 are Euler angles in radians
        try:
            r = Rotation.from_euler('xyz', [ori1, ori2, ori3])
            quat = r.as_quat()  # Returns [x, y, z, w]
            
            pose_msg.pose.orientation.x = float(quat[0])
            pose_msg.pose.orientation.y = float(quat[1])
            pose_msg.pose.orientation.z = float(quat[2])
            pose_msg.pose.orientation.w = float(quat[3])
            
        except Exception as e:
            # Fallback to identity quaternion
            pose_msg.pose.orientation.w = 1.0
            pose_msg.pose.orientation.x = 0.0
            pose_msg.pose.orientation.y = 0.0
            pose_msg.pose.orientation.z = 0.0
            
            if self.error_count % 100 == 0:
                self.get_logger().warn(f'Orientation conversion failed: {e}')
        
        # Publish
        self.pose_publishers[sensor_id].publish(pose_msg)
    
    def shutdown(self):
        """Clean shutdown"""
        self.get_logger().info('Shutting down...')
        self.stop()
        
        self.get_logger().info('=== Statistics ===')
        self.get_logger().info(f'Total frames published: {self.frame_count}')
        self.get_logger().info(f'Total errors: {self.error_count}')
        if self.frame_count > 0:
            success_rate = (self.frame_count / (self.frame_count + self.error_count)) * 100
            self.get_logger().info(f'Success rate: {success_rate:.1f}%')


def main(args=None):
    rclpy.init(args=args)
    
    node = ViperCPPNode()
    
    try:
        if node.start():
            node.get_logger().info('='*60)
            node.get_logger().info('Viper C++ Driver Running')
            node.get_logger().info('='*60)
            node.get_logger().info('Publishing sensor data to:')
            for sensor_id, sensor_name in node.sensor_names.items():
                topic = f'{node.topic_prefix}/{sensor_name}/pose'
                node.get_logger().info(f'  {topic}')
            node.get_logger().info('='*60)
            
            rclpy.spin(node)
        else:
            node.get_logger().error('Failed to start viper_test')
            
    except KeyboardInterrupt:
        node.get_logger().info('Keyboard interrupt received')
    finally:
        node.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
