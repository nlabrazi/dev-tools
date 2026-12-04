@Library('nabster-ci') _

pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    stages {
        stage('Notify start') {
            steps {
                notifyTelegram('started')
                sh 'rm -rf .security-reports'
            }
        }

        stage('Python CI') {
            agent {
                docker {
                    image 'python:3.12'
                    reuseNode true
                }
            }

            stages {
                stage('Install') {
                    steps {
                        sh 'python -m venv .venv'
                        sh '.venv/bin/python -m pip install -r requirements.txt'
                    }
                }

                stage('Unit tests') {
                    steps {
                        sh '.venv/bin/python -m coverage run --source=core,utils,run -m tests'
                        sh '.venv/bin/python -m coverage report --fail-under=70'
                    }
                }
            }
        }

        stage('Security scan') {
            steps {
                securityScan(
                    semgrepConfigs: ['p/owasp-top-ten', 'p/python']
                )
            }
        }
    }

    post {
        success {
            notifyTelegram('success')
        }

        failure {
            notifyTelegram('failed')
        }
    }
}
