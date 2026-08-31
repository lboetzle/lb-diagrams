workspace "lb-diagrams" "The sample model shipped with the repo - publish your own to replace it" {

    model {
        author = person "Author" "Writes architecture as code"
        reader = person "Reader" "Browses the model in a browser"

        agent = softwareSystem "AI agent" "Kiro, Claude Code, any MCP client"

        server = softwareSystem "Diagram server" "Renders diagram source into images" {
            api  = container "lb-diagram-api" "Python" "One HTTP door on port 9230"
            puml = container "PlantUML" "Java" "Renders UML and C4 source"
            strz = container "Structurizr" "Java" "Holds and shows the C4 model"
            exca = container "Excalidraw" "JavaScript" "Hand-drawn sketches"
        }

        author -> agent  "Asks for a diagram"
        agent  -> api    "Sends diagram source" "HTTP/JSON"
        api    -> puml   "Renders through" "HTTP"
        api    -> strz   "Publishes to" "file + restart"
        api    -> exca   "Publishes scenes for"
        reader -> strz   "Browses the model in"
    }

    views {
        systemContext server "Context" {
            include *
            autolayout lr
        }

        container server "Containers" {
            include *
            autolayout lr
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
        }
    }
}
