#!/usr/bin/env python3
"""
Website Change Monitor Automation Script
Monitors websites for changes and sends notifications
"""

import requests
import hashlib
import json
import time
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from pathlib import Path
import logging
from bs4 import BeautifulSoup
import schedule

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('website_monitor.log'),
        logging.StreamHandler()
    ]
)

class WebsiteMonitor:
    def __init__(self, config_file='monitor_config.json'):
        self.config_file = Path(config_file)
        self.data_file = Path('website_data.json')
        self.config = self.load_config()
        self.website_data = self.load_website_data()
        
        # Headers to avoid being blocked
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
    
    def load_config(self):
        """Load configuration from JSON file"""
        if not self.config_file.exists():
            self.create_default_config()
        
        try:
            with open(self.config_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"Error loading config: {e}")
            return self.get_default_config()
    
    def create_default_config(self):
        """Create a default configuration file"""
        default_config = self.get_default_config()
        
        with open(self.config_file, 'w') as f:
            json.dump(default_config, f, indent=2)
        
        logging.info(f"Created default config file: {self.config_file}")
        print(f"📝 Please edit {self.config_file} with your settings before running!")
    
    def get_default_config(self):
        """Return default configuration"""
        return {
            "websites": [
                {
                    "name": "Example News Site",
                    "url": "https://example.com/news",
                    "selector": "h1",  # CSS selector for specific content
                    "enabled": False
                },
                {
                    "name": "Product Price",
                    "url": "https://example-shop.com/product/123",
                    "selector": ".price",
                    "enabled": False
                }
            ],
            "notifications": {
                "email": {
                    "enabled": False,
                    "smtp_server": "smtp.gmail.com",
                    "smtp_port": 587,
                    "sender_email": "your-email@gmail.com",
                    "sender_password": "your-app-password",
                    "recipient_email": "recipient@gmail.com"
                },
                "desktop": {
                    "enabled": True
                }
            },
            "check_interval_minutes": 30,
            "timeout_seconds": 10
        }
    
    def load_website_data(self):
        """Load previous website data"""
        if not self.data_file.exists():
            return {}
        
        try:
            with open(self.data_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"Error loading website data: {e}")
            return {}
    
    def save_website_data(self):
        """Save website data to file"""
        try:
            with open(self.data_file, 'w') as f:
                json.dump(self.website_data, f, indent=2)
        except Exception as e:
            logging.error(f"Error saving website data: {e}")
    
    def get_website_content(self, url, selector=None):
        """Fetch and parse website content"""
        try:
            response = requests.get(
                url, 
                headers=self.headers, 
                timeout=self.config['timeout_seconds']
            )
            response.raise_for_status()
            
            if selector:
                soup = BeautifulSoup(response.text, 'html.parser')
                elements = soup.select(selector)
                content = ' '.join([elem.get_text().strip() for elem in elements])
            else:
                content = response.text
            
            return content.strip()
            
        except requests.exceptions.RequestException as e:
            logging.error(f"Error fetching {url}: {e}")
            return None
        except Exception as e:
            logging.error(f"Error parsing content from {url}: {e}")
            return None
    
    def get_content_hash(self, content):
        """Generate hash of content for comparison"""
        return hashlib.md5(content.encode('utf-8')).hexdigest()
    
    def send_email_notification(self, subject, message):
        """Send email notification"""
        if not self.config['notifications']['email']['enabled']:
            return False
        
        try:
            email_config = self.config['notifications']['email']
            
            msg = MIMEMultipart()
            msg['From'] = email_config['sender_email']
            msg['To'] = email_config['recipient_email']
            msg['Subject'] = subject
            
            msg.attach(MIMEText(message, 'plain'))
            
            server = smtplib.SMTP(email_config['smtp_server'], email_config['smtp_port'])
            server.starttls()
            server.login(email_config['sender_email'], email_config['sender_password'])
            
            text = msg.as_string()
            server.sendmail(email_config['sender_email'], email_config['recipient_email'], text)
            server.quit()
            
            logging.info("Email notification sent successfully")
            return True
            
        except Exception as e:
            logging.error(f"Error sending email: {e}")
            return False
    
    def send_desktop_notification(self, title, message):
        """Send desktop notification"""
        if not self.config['notifications']['desktop']['enabled']:
            return
        
        try:
            # Try different notification methods based on OS
            import platform
            
            if platform.system() == "Windows":
                import win10toast
                toaster = win10toast.ToastNotifier()
                toaster.show_toast(title, message, duration=10)
            elif platform.system() == "Darwin":  # macOS
                import subprocess
                subprocess.run([
                    'osascript', '-e', 
                    f'display notification "{message}" with title "{title}"'
                ])
            else:  # Linux
                import subprocess
                subprocess.run(['notify-send', title, message])
                
            logging.info("Desktop notification sent")
            
        except ImportError:
            logging.warning("Desktop notifications not available (missing dependencies)")
        except Exception as e:
            logging.error(f"Error sending desktop notification: {e}")
    
    def check_website(self, website):
        """Check a single website for changes"""
        name = website['name']
        url = website['url']
        selector = website.get('selector')
        
        logging.info(f"Checking website: {name}")
        
        # Get current content
        current_content = self.get_website_content(url, selector)
        
        if current_content is None:
            logging.error(f"Failed to fetch content from {name}")
            return False
        
        current_hash = self.get_content_hash(current_content)
        
        # Check if this is the first time checking this website
        if name not in self.website_data:
            self.website_data[name] = {
                'url': url,
                'last_hash': current_hash,
                'last_check': datetime.now().isoformat(),
                'last_content': current_content[:200] + "..." if len(current_content) > 200 else current_content
            }
            logging.info(f"First time checking {name} - baseline saved")
            return True
        
        # Compare with previous hash
        previous_hash = self.website_data[name]['last_hash']
        
        if current_hash != previous_hash:
            # Content has changed!
            logging.info(f"🚨 CHANGE DETECTED on {name}!")
            
            # Prepare notification
            subject = f"Website Change Alert: {name}"
            message = f"""
Website: {name}
URL: {url}
Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Previous content preview:
{self.website_data[name]['last_content']}

New content preview:
{current_content[:200] + "..." if len(current_content) > 200 else current_content}

Check the website for full details: {url}
            """
            
            # Send notifications
            self.send_email_notification(subject, message)
            self.send_desktop_notification("Website Changed!", f"{name} has been updated")
            
            # Update stored data
            self.website_data[name].update({
                'last_hash': current_hash,
                'last_check': datetime.now().isoformat(),
                'last_content': current_content[:200] + "..." if len(current_content) > 200 else current_content,
                'change_detected': datetime.now().isoformat()
            })
            
            return True
        else:
            logging.info(f"No changes detected for {name}")
            self.website_data[name]['last_check'] = datetime.now().isoformat()
            return True
    
    def check_all_websites(self):
        """Check all enabled websites"""
        logging.info("=" * 50)
        logging.info("Starting website monitoring cycle")
        
        enabled_websites = [w for w in self.config['websites'] if w.get('enabled', False)]
        
        if not enabled_websites:
            logging.warning("No websites enabled for monitoring")
            return
        
        for website in enabled_websites:
            try:
                self.check_website(website)
                time.sleep(2)  # Be polite to servers
            except Exception as e:
                logging.error(f"Error checking {website['name']}: {e}")
        
        # Save updated data
        self.save_website_data()
        logging.info("Monitoring cycle completed")
    
    def run_once(self):
        """Run monitoring once"""
        self.check_all_websites()
    
    def run_scheduler(self):
        """Run continuous monitoring with scheduler"""
        interval = self.config['check_interval_minutes']
        
        # Schedule the monitoring
        schedule.every(interval).minutes.do(self.check_all_websites)
        
        print(f"🔄 Website monitoring started (checking every {interval} minutes)")
        print("Press Ctrl+C to stop")
        
        # Run once immediately
        self.check_all_websites()
        
        # Keep running
        try:
            while True:
                schedule.run_pending()
                time.sleep(60)
        except KeyboardInterrupt:
            print("\n👋 Monitoring stopped by user")
            logging.info("Monitoring stopped by user")

def main():
    print("🌐 Website Change Monitor")
    print("=" * 30)
    
    monitor = WebsiteMonitor()
    
    # Check if config needs setup
    if not any(w.get('enabled', False) for w in monitor.config['websites']):
        print("⚠️  No websites are enabled for monitoring!")
        print(f"Please edit '{monitor.config_file}' to add websites and enable notifications.")
        
        setup_choice = input("\nWould you like to see a setup example? (y/n): ").strip().lower()
        if setup_choice in ['y', 'yes']:
            print("\nExample configuration:")
            print(json.dumps(monitor.get_default_config(), indent=2))
        return
    
    print("Choose monitoring mode:")
    print("1. Run once")
    print("2. Run continuously (scheduled)")
    
    choice = input("Enter your choice (1-2): ").strip()
    
    if choice == '1':
        print("🔍 Running single check...")
        monitor.run_once()
        print("✅ Check completed!")
    elif choice == '2':
        monitor.run_scheduler()
    else:
        print("Invalid choice. Exiting.")

if __name__ == "__main__":
    # Install required packages reminder
    required_packages = ['requests', 'beautifulsoup4', 'schedule']
    print("Required packages:", ', '.join(required_packages))
    print("Install with: pip install", ' '.join(required_packages))
    print()
    
    main()
