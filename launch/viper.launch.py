from launch import LaunchDescription
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
import os


def generate_launch_description():
    pkg_dir = get_package_share_directory('viper_cpp_driver')
    config_file = os.path.join(pkg_dir, 'config', 'viper_config.yaml')
    
    return LaunchDescription([
        Node(
            package='viper_cpp_driver',
            executable='viper_node',
            name='viper_cpp_node',
            output='screen',
            parameters=[config_file]
        )
    ])
