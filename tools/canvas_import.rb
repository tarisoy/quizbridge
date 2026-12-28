# Read a package with Canvas's own quiz importer (gems/plugins/qti_exporter of instructure/canvas-lms) outside Canvas.
#
# Usage: ruby canvas_import.rb CANVAS_CHECKOUT FOLDER > questions.json   (needs the gems activesupport, nokogiri, sanitize)
#
# FOLDER is what instructure/QTIMigrationTool made of the package, which is Canvas's first step too. The parts of
# Canvas that the importer only mentions are replaced by the small stand-ins below.
require "bigdecimal/util"
require "cgi"
require "json"
require "logger"
require "pathname"
require "active_support"
require "active_support/core_ext"
require "nokogiri"

canvas, folder = ARGV

module Rails
  def self.root = Pathname.new("/nowhere")
end

module SafeYAML
  def self.whitelist_class!(*) = nil
end

class AssessmentQuestion
  ALL_QUESTION_TYPES = %w[multiple_answers_question fill_in_multiple_blanks_question matching_question true_false_question
                          multiple_choice_question short_answer_question essay_question numerical_question calculated_question
                          multiple_dropdowns_question text_only_question file_upload_question].freeze
end

module Canvas
  module Migration
    class Migrator; end

    def self.logger = @logger ||= Logger.new($stderr, level: Logger::ERROR)
  end
end

module CC
  module Importer
    module Canvas
      module QuizMetadataConverter; end
    end
  end
end

$LOAD_PATH << "#{canvas}/gems/canvas_sanitize/lib"
require "canvas_sanitize"
load "#{canvas}/lib/canvas/migration/xml_helper.rb"
load "#{canvas}/lib/package_root.rb"
importer = "#{canvas}/gems/plugins/qti_exporter/lib"
load "#{importer}/qti.rb"
%w[flavors html_helper assessment_item_converter choice_interaction associate_interaction extended_text_interaction
   numeric_interaction question_type_educated_guesser converter].each { |name| load "#{importer}/qti/#{name}.rb" }

# a quiz package is imported without a flavor, a course package as one that Canvas wrote
puts JSON.generate([nil, Qti::Flavors::CANVAS].map { |flavor| Qti.convert_questions("#{folder}/imsmanifest.xml", flavor:) })
