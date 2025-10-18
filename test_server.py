#!/usr/bin/env python3
"""
Test script for SSH MCP Server
Tests basic functionality before deployment
"""

import os
import sys
from dotenv import load_dotenv
import paramiko
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment
load_dotenv()

SSH_HOST = os.getenv("SSH_HOST")
SSH_PORT = int(os.getenv("SSH_PORT", "22"))
SSH_USERNAME = os.getenv("SSH_USERNAME")
SSH_PASSWORD = os.getenv("SSH_PASSWORD")
SSH_KEY_PATH = os.getenv("SSH_KEY_PATH")
SSH_KEY_PASSPHRASE = os.getenv("SSH_KEY_PASSPHRASE")


def test_ssh_connection():
    """Test SSH connection"""
    logger.info("Testing SSH connection...")

    if not SSH_HOST or not SSH_USERNAME:
        logger.error("SSH_HOST and SSH_USERNAME must be set")
        return False

    try:
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        # Try key-based auth first
        if SSH_KEY_PATH and os.path.exists(SSH_KEY_PATH):
            logger.info(f"Connecting with SSH key: {SSH_KEY_PATH}")
            key = paramiko.RSAKey.from_private_key_file(
                SSH_KEY_PATH,
                password=SSH_KEY_PASSPHRASE
            )
            client.connect(
                hostname=SSH_HOST,
                port=SSH_PORT,
                username=SSH_USERNAME,
                pkey=key,
                timeout=10
            )
        elif SSH_PASSWORD:
            logger.info("Connecting with password")
            client.connect(
                hostname=SSH_HOST,
                port=SSH_PORT,
                username=SSH_USERNAME,
                password=SSH_PASSWORD,
                timeout=10
            )
        else:
            logger.error("No authentication method provided")
            return False

        logger.info("✅ SSH connection successful")

        # Test command execution
        logger.info("Testing command execution...")
        stdin, stdout, stderr = client.exec_command("whoami")
        result = stdout.read().decode().strip()
        logger.info(f"✅ Command execution successful. User: {result}")

        # Test file operations
        logger.info("Testing SFTP file operations...")
        sftp = client.open_sftp()
        files = sftp.listdir(".")
        logger.info(f"✅ SFTP successful. Found {len(files)} files in home directory")

        sftp.close()
        client.close()

        return True

    except Exception as e:
        logger.error(f"❌ SSH connection failed: {e}")
        return False


def test_environment():
    """Test environment configuration"""
    logger.info("Testing environment configuration...")

    errors = []

    if not SSH_HOST:
        errors.append("SSH_HOST not set")

    if not SSH_USERNAME:
        errors.append("SSH_USERNAME not set")

    if not SSH_PASSWORD and not SSH_KEY_PATH:
        errors.append("Neither SSH_PASSWORD nor SSH_KEY_PATH set")

    if SSH_KEY_PATH and not os.path.exists(SSH_KEY_PATH):
        errors.append(f"SSH_KEY_PATH points to non-existent file: {SSH_KEY_PATH}")

    if errors:
        logger.error("❌ Environment configuration errors:")
        for error in errors:
            logger.error(f"  - {error}")
        return False

    logger.info("✅ Environment configuration valid")
    return True


def main():
    """Run all tests"""
    logger.info("=" * 60)
    logger.info("SSH MCP Server - Pre-deployment Tests")
    logger.info("=" * 60)

    all_passed = True

    # Test 1: Environment
    if not test_environment():
        all_passed = False
        logger.error("\n❌ Environment test failed")
        logger.info("\nPlease check your .env file and ensure all required variables are set.")
        sys.exit(1)

    # Test 2: SSH Connection
    if not test_ssh_connection():
        all_passed = False
        logger.error("\n❌ SSH connection test failed")
        logger.info("\nPlease check:")
        logger.info("1. SSH_HOST is reachable")
        logger.info("2. SSH credentials are correct")
        logger.info("3. Firewall allows SSH connections")
        sys.exit(1)

    # Summary
    logger.info("\n" + "=" * 60)
    if all_passed:
        logger.info("✅ All tests passed! Ready for deployment.")
        logger.info("\nNext steps:")
        logger.info("1. Deploy to your server (see DEPLOYMENT.md)")
        logger.info("2. Configure nginx reverse proxy")
        logger.info("3. Add SSL certificate")
        logger.info("4. Connect to ChatGPT")
    else:
        logger.error("❌ Some tests failed. Please fix issues before deployment.")
        sys.exit(1)

    logger.info("=" * 60)


if __name__ == "__main__":
    main()
